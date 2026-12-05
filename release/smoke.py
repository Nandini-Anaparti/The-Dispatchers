"""Exercise the classroom demo through the frontend proxy using seeded accounts."""

import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE_URL = "http://frontend"
DEMO_PASSWORD = "DispatchersDemo123!"


def request(path, *, method="GET", token=None, body=None, expected=200):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"
    data = None if body is None else json.dumps(body).encode()
    try:
        response = urlopen(Request(BASE_URL + path, data, headers, method=method), timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        if response.status != expected:
            raise RuntimeError(f"{method} {path}: expected {expected}, got {response.status}: {raw!r}")
        if response.headers.get_content_type() == "application/json":
            return json.loads(raw)
        return raw


def login(role):
    return request("/auth/login", method="POST", body={
        "email": f"{role}@example.com", "password": DEMO_PASSWORD,
    })["access_token"]


def main():
    assert b"<!doctype html>" in request("/").lower()
    assert request("/frontend/styles.css")
    assert request("/frontend/restaurant-orders.html")
    assert request("/frontend/reports.html")
    assert request("/docs")
    assert request("/health") == {"status": "ok"}
    assert any(restaurant["id"] == 1 for restaurant in request("/restaurants"))
    customer, manager, admin = (login(role) for role in ("customer", "manager", "admin"))
    orders = "/customers/101/orders"
    request(orders, expected=401)
    request(orders, token=manager, expected=403)
    request("/restaurants/2/orders", token=manager, expected=403)

    request("/customers/101/cart/items", method="POST", token=customer,
            body={"menu_item_id": 1, "quantity": 1})
    order = request("/customers/101/checkout", method="POST", token=customer, expected=201)
    assert order["status"] == "placed" and order["delivery_address"]
    order_id = order["id"]
    order_status = f"/restaurants/1/orders/{order_id}/status"
    for status in ("preparing", "ready"):
        assert request(order_status, method="PATCH", token=manager,
                       body={"status": status})["status"] == status

    request("/deliveries", method="POST", token=admin, body={"order_id": 2}, expected=409)
    request("/deliveries", method="POST", token=manager, body={"order_id": order_id}, expected=403)
    delivery = request("/deliveries", method="POST", token=admin,
                       body={"order_id": order_id}, expected=201)
    delivery_url = f"/deliveries/{delivery['id']}"
    request(f"{delivery_url}/status", method="PATCH", token=admin,
            body={"status": "out_for_delivery"}, expected=409)
    request(order_status, method="PATCH", token=manager, body={"status": "delivered"}, expected=409)
    request(f"{delivery_url}/driver", method="PUT", token=admin, body={"driver_id": 42})
    for status in ("out_for_delivery", "completed"):
        assert request(f"{delivery_url}/status", method="PATCH", token=admin,
                       body={"status": status})["status"] == status
    assert request(f"{orders}/{order_id}", token=customer)["status"] == "delivered"
    revenue = request("/reports/revenue-by-restaurant", token=admin)
    assert next(row for row in revenue if row["restaurant_id"] == 1)["revenue"] >= 35.96
    items = request("/reports/most-ordered-items", token=admin)
    assert any(row["menu_item_id"] == 1 and row["total_quantity"] >= 1 for row in items)
    counts = request("/reports/order-counts-by-status", token=admin)
    assert any(row["status"] == "delivered" and row["count"] >= 1 for row in counts)
    print(f"Demo passed: order {order_id}, completed delivery {delivery['id']}, and all three reports.")


if __name__ == "__main__":
    main()
