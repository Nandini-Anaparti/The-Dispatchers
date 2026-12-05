const orderHistory = document.getElementById("order-history");
const orderHistoryStatus = document.getElementById("order-history-status");
const orderHistoryError = document.getElementById("order-history-error");
const orderHistoryLogin = document.getElementById("order-history-login");
const orderDateFormat = new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short"
});

function orderMoney(amount) {
    return "$" + amount.toFixed(2);
}

function orderElement(tag, text) {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
}
// Statuses from which an order can have a delivery (the order is ready or later).
const deliveryStatuses = ["ready", "out_for_delivery", "delivered", "completed"];
const pendingCancellations = new Set();

function deliveryText(delivery) {
    const status = delivery.status[0].toUpperCase() + delivery.status.slice(1).replaceAll("_", " ");
    const driver = delivery.driver_id === null ? "no driver yet" : "driver #" + delivery.driver_id;
    return "Delivery: " + status + " · " + driver;
}

async function showDelivery(order, line, headers) {
    try {
        const response = await fetch(
            `/customers/${order.customer_id}/orders/${order.id}/delivery`,
            { headers }
        );
        if (response.status === 404) {
            line.textContent = "Delivery: not arranged yet";
            return;
        }
        if (!response.ok) {
            throw new Error("Delivery request failed");
        }
        line.textContent = deliveryText(await response.json());
    } catch {
        line.textContent = "Delivery details are unavailable right now.";
    }
}

async function cancelOrder(order, headers, button) {
    if (button.disabled || pendingCancellations.has(order.id) ||
        !window.confirm("Cancel order #" + order.id + "? This cannot be undone.")) {
        return;
    }
    pendingCancellations.add(order.id);
    button.disabled = true;
    let cancelled = false;
    orderHistoryError.textContent = "";
    try {
        const response = await fetch(
            `/customers/${order.customer_id}/orders/${order.id}/cancel`,
            { method: "POST", headers }
        );
        if (!response.ok) {
            orderHistoryError.textContent = response.status === 409
                ? "Order #" + order.id + " can no longer be cancelled."
                : response.status === 401
                    ? "Your login has expired. Please sign in again."
                    : "Could not cancel order #" + order.id + ".";
            if (response.status === 409) {
                await loadOrderHistory();
            }
            return;
        }
        cancelled = true;
        await loadOrderHistory();
        orderHistoryStatus.textContent = "Order #" + order.id + " was cancelled.";
    } catch {
        orderHistoryError.textContent = "Could not cancel the order. Try again.";
    } finally {
        pendingCancellations.delete(order.id);
        const currentButton = document.getElementById(button.id);
        if (currentButton) {
            currentButton.disabled = cancelled;
        }
    }
}

function renderOrder(order, headers) {
    const card = document.createElement("article");
    card.className = "restaurant-card";
    const date = orderElement("time", orderDateFormat.format(new Date(order.created_at)));
    date.dateTime = order.created_at;
    const status = order.status[0].toUpperCase() + order.status.slice(1).replaceAll("_", " ");
    const total = orderElement("p", "Total " + orderMoney(order.total));
    total.className = "price";

    const details = document.createElement("details");
    const items = document.createElement("ul");
    for (const item of order.items) {
        items.append(orderElement(
            "li",
            `${item.quantity} × ${item.name} at ${orderMoney(item.unit_price)} each — ${orderMoney(item.line_total)}`
        ));
    }
    details.append(
        orderElement("summary", "View order items"),
        items,
        orderElement("p", "Subtotal " + orderMoney(order.subtotal)),
        orderElement("p", "Delivery fee " + orderMoney(order.delivery_fee))
    );
    if (order.delivery_address) {
        details.append(
            orderElement("p", "Delivery address: " + order.delivery_address)
        );
    }
    card.append(orderElement("h2", "Order #" + order.id), date,
        orderElement("p", "Restaurant #" + order.restaurant_id),
        orderElement("p", status), total, details);
    if (deliveryStatuses.includes(order.status)) {
        const line = orderElement("p", "Loading delivery…");
        line.className = "order-delivery";
        card.append(line);
        showDelivery(order, line, headers);
    }
    if (order.status === "placed") {
        const cancel = orderElement("button", "Cancel order");
        cancel.type = "button";
        cancel.id = "cancel-order-" + order.id;
        cancel.className = "secondary";
        cancel.disabled = pendingCancellations.has(order.id);
        cancel.addEventListener("click", () => cancelOrder(order, headers, cancel));
        card.append(cancel);
    }
    return card;
}

function showOrderSignIn() {
    orderHistoryError.textContent = "Sign in to view your orders.";
    orderHistoryLogin.hidden = false;
}

async function loadOrderHistory() {
    try {
        const token = sessionStorage.getItem("access_token");
        if (!token) {
            showOrderSignIn();
            return;
        }

        const headers = { Authorization: "Bearer " + token };
        const session = await fetch("/auth/me", { headers });
        if (session.status === 401) {
            sessionStorage.removeItem("access_token");
            showOrderSignIn();
            return;
        }
        if (!session.ok) {
            throw new Error("Session check failed");
        }
        const customer = await session.json();
        if (customer.role !== "customer") {
            orderHistoryError.textContent = "Order history is available to customer accounts.";
            return;
        }

        const response = await fetch(`/customers/${customer.id}/orders`, { headers });
        if (response.status === 401) {
            sessionStorage.removeItem("access_token");
            showOrderSignIn();
            return;
        }
        if (response.status === 403) {
            orderHistoryError.textContent = "You can only view your own orders.";
            return;
        }
        if (!response.ok) {
            throw new Error("Order history request failed");
        }

        const orders = await response.json();
        orderHistory.replaceChildren(...orders.map(order => renderOrder(order, headers)));
        if (orders.length === 0) {
            orderHistoryStatus.textContent = "You haven't placed any orders yet.";
            return;
        }
        const placedId = new URLSearchParams(window.location.search).get("placed");
        if (placedId) {
            orderHistoryStatus.textContent = `Order #${placedId} placed! You can see it below.`;
        }
    } catch {
        orderHistoryError.textContent = "Could not load your orders. Refresh to try again.";
    } finally {
        if (orderHistoryStatus.textContent === "Loading your orders…") {
            orderHistoryStatus.textContent = "";
        }
    }
}

loadOrderHistory();
