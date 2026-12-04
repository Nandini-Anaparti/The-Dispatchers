// Admin-only page that shows the three read-only reports.

// numberFrom: the first column index that holds numbers (right-aligned).
function fillTable(bodyId, rows, emptyText, columns, numberFrom) {
    const body = $(bodyId);
    body.replaceChildren();

    if (rows.length === 0) {
        const row = el("tr");
        const cell = el("td", emptyText, "report-empty");
        cell.colSpan = columns;
        row.appendChild(cell);
        body.appendChild(row);
        return;
    }

    for (const values of rows) {
        const row = el("tr");
        values.forEach((value, index) => {
            row.appendChild(el("td", value, index >= numberFrom ? "num" : null));
        });
        body.appendChild(row);
    }
}

async function loadReports() {
    try {
        const [revenue, items, counts] = await Promise.all([
            api("GET", "/reports/revenue-by-restaurant"),
            api("GET", "/reports/most-ordered-items?limit=10"),
            api("GET", "/reports/order-counts-by-status")
        ]);

        fillTable("revenue-body",
            revenue.map(r => [r.restaurant_name, money(r.revenue)]),
            "No restaurants yet.", 2, 1);

        fillTable("items-body",
            items.map((item, i) => [String(i + 1), item.name, String(item.total_quantity), String(item.order_count)]),
            "No orders yet.", 4, 2);

        fillTable("status-body",
            counts.map(c => [label(c.status), String(c.count)]),
            "No orders yet.", 2, 1);

        showSuccess("Updated " + new Date().toLocaleTimeString() + ".");
    } catch (error) {
        showError(error.message);
    }
}

async function start() {
    const user = await requireRole(["admin"], "Only admins can view reports.");
    if (!user) {
        return;
    }
    $("reports-content").hidden = false;
    $("refresh-button").addEventListener("click", loadReports);
    await loadReports();
}

start();
