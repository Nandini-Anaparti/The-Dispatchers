// Restaurant owners move orders through preparation.
// Admins can do that too, and also run the delivery steps once an order is ready.

// Status changes a restaurant may make (delivery-controlled ones are left out on purpose).
const RESTAURANT_ACTIONS = {
    placed: [["preparing", "Start preparing"], ["cancelled", "Cancel order"]],
    preparing: [["ready", "Mark ready"], ["cancelled", "Cancel order"]],
    delivered: [["completed", "Mark completed"]]
};

let isAdmin = false;

function selectedRestaurant() {
    return $("restaurant-select").value;
}

async function loadOrders() {
    const restaurantId = selectedRestaurant();
    const list = $("order-list");
    list.replaceChildren();
    $("empty-message").hidden = true;

    if (!restaurantId) {
        return;
    }

    try {
        const orders = await api("GET", "/restaurants/" + restaurantId + "/orders");
        $("empty-message").hidden = orders.length > 0;

        for (const order of orders) {
            list.appendChild(await orderCard(order));
        }
    } catch (error) {
        showError(error.message);
    }
}

async function orderCard(order) {
    const card = el("article", null, "staff-card");

    const heading = el("h2", "Order #" + order.id + " ");
    heading.appendChild(el("span", label(order.status), "status-badge status-" + order.status));
    card.appendChild(heading);

    const created = new Date(order.created_at).toLocaleString();
    card.appendChild(el("p", "Placed " + created + " · Total " + money(order.total)));

    if (order.delivery_address) {
        card.appendChild(el("p", "Deliver to: " + order.delivery_address));
    }

    const items = el("ul");
    for (const item of order.items) {
        items.appendChild(el("li", item.quantity + " × " + item.name + " (" + money(item.line_total) + ")"));
    }
    card.appendChild(items);

    const actions = el("div", null, "staff-actions");
    for (const [status, text] of RESTAURANT_ACTIONS[order.status] || []) {
        const button = el("button", text);
        button.type = "button";
        if (status === "cancelled") {
            button.className = "secondary";
        }
        button.addEventListener("click", () => changeOrderStatus(order.id, status));
        actions.appendChild(button);
    }
    card.appendChild(actions);

    if (isAdmin && ["ready", "out_for_delivery", "delivered", "completed"].includes(order.status)) {
        card.appendChild(await deliveryPanel(order));
    }

    return card;
}

async function deliveryPanel(order) {
    const panel = el("div", null, "delivery-panel");
    panel.appendChild(el("h3", "Delivery"));

    let delivery = null;
    try {
        delivery = await api("GET", "/deliveries/order/" + order.id);
    } catch (error) {
        if (error.status !== 404) {
            panel.appendChild(el("p", error.message, "error"));
            return panel;
        }
    }

    if (!delivery) {
        panel.appendChild(el("p", "No delivery yet."));
        const create = el("button", "Create delivery");
        create.type = "button";
        create.addEventListener("click", () => run(
            () => api("POST", "/deliveries", { order_id: order.id }),
            "Delivery created for order #" + order.id + "."
        ));
        panel.appendChild(create);
        return panel;
    }

    const driver = delivery.driver_id ? "Driver #" + delivery.driver_id : "No driver assigned";
    panel.appendChild(el("p", "Delivery #" + delivery.id + " · " + label(delivery.status) + " · " + driver));

    const actions = el("div", null, "staff-actions");

    if (delivery.status === "pending") {
        const input = document.createElement("input");
        input.type = "number";
        input.min = "1";
        input.placeholder = "Driver ID";
        input.setAttribute("aria-label", "Driver ID for delivery " + delivery.id);
        input.value = delivery.driver_id || "";

        const assign = el("button", delivery.driver_id ? "Change driver" : "Assign driver", "secondary");
        assign.type = "button";
        assign.addEventListener("click", () => {
            const driverId = Number(input.value);
            if (!Number.isInteger(driverId) || driverId < 1) {
                showError("Enter a driver ID (a whole number above 0).");
                return;
            }
            run(() => api("PUT", "/deliveries/" + delivery.id + "/driver", { driver_id: driverId }),
                "Driver #" + driverId + " assigned.");
        });

        const dispatch = el("button", "Send out for delivery");
        dispatch.type = "button";
        dispatch.disabled = !delivery.driver_id;
        dispatch.title = delivery.driver_id ? "" : "Assign a driver first";
        dispatch.addEventListener("click", () => run(
            () => api("PATCH", "/deliveries/" + delivery.id + "/status", { status: "out_for_delivery" }),
            "Order #" + order.id + " is out for delivery."
        ));

        actions.append(input, assign, dispatch);
    } else if (delivery.status === "out_for_delivery") {
        const complete = el("button", "Mark delivered");
        complete.type = "button";
        complete.addEventListener("click", () => run(
            () => api("PATCH", "/deliveries/" + delivery.id + "/status", { status: "completed" }),
            "Order #" + order.id + " delivered."
        ));
        actions.appendChild(complete);
    }

    panel.appendChild(actions);
    return panel;
}

async function changeOrderStatus(orderId, status) {
    if (status === "cancelled" && !window.confirm("Cancel order #" + orderId + "? This cannot be undone.")) {
        return;
    }
    await run(
        () => api("PATCH", "/restaurants/" + selectedRestaurant() + "/orders/" + orderId + "/status", { status: status }),
        "Order #" + orderId + " is now " + label(status) + "."
    );
}

// Runs one action, shows the result, then reloads the list so the page always matches saved data.
async function run(action, successText) {
    try {
        await action();
        showSuccess(successText);
    } catch (error) {
        showError(error.message);
    }
    await loadOrders();
}

async function start() {
    const user = await requireRole(
        ["restaurant owner", "admin"],
        "Only restaurant owners and admins can manage orders."
    );
    if (!user) {
        return;
    }

    isAdmin = user.role === "admin";
    $("role-hint").textContent = isAdmin
        ? "Move orders through preparation, then create and track their delivery once they are ready."
        : "Move your restaurant's orders through preparation. Delivery is handled by an admin once an order is ready.";

    try {
        const restaurants = await api("GET", "/restaurants/mine");
        const select = $("restaurant-select");
        for (const restaurant of restaurants) {
            select.add(new Option(restaurant.id + ": " + restaurant.name, restaurant.id));
        }
        $("orders-content").hidden = false;

        if (restaurants.length === 0) {
            showError("You do not manage any restaurants yet.");
            return;
        }
        select.addEventListener("change", () => { showSuccess(""); loadOrders(); });
        $("refresh-button").addEventListener("click", loadOrders);
        await loadOrders();
    } catch (error) {
        $("orders-content").hidden = false;
        showError(error.message);
    }
}

start();
