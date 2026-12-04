"""M3 end-to-end workflow through the real API:

Customer -> Restaurant/Menu -> Cart -> Checkout -> Order -> Delivery -> Completion -> Reports

Also covers the M3 exception scenarios (unavailable item, price change, address
change, cancellation and invalid transitions). Every test uses temporary JSON files.
"""

import json

import pytest
from fastapi.testclient import TestClient

from app.core.auth import create_access_token
from app.main import app

ADMIN_ID, OWNER_ID = 900, 901


def _staff(uid, role, restaurant_ids=()):
    return {"id": uid, "name": role.title(), "email": f"staff{uid}@example.com", "role": role,
            "is_active": True, "password_hash": "x", "restaurant_ids": list(restaurant_ids)}


@pytest.fixture
def e2e(tmp_path, monkeypatch):
    files = {
        "restaurants.json": [{"id": 1, "name": "La Test", "cuisine": "Italian", "rating": 4.5,
                              "delivery_time_minutes": 20, "delivery_fee": 2.0,
                              "address": "1 Main St", "is_open": True}],
        "menu_items.json": [
            {"id": 1, "restaurant_id": 1, "name": "Pizza", "description": "d", "price": 10.0,
             "is_available": True, "is_active": True},
            {"id": 2, "restaurant_id": 1, "name": "Salad", "description": "d", "price": 5.0,
             "is_available": True, "is_active": True},
        ],
        "users.json": [_staff(ADMIN_ID, "admin"), _staff(OWNER_ID, "restaurant owner", [1])],
        "carts.json": [], "orders.json": [], "deliveries.json": [],
    }
    for name, content in files.items():
        (tmp_path / name).write_text(json.dumps(content), encoding="utf-8")
        monkeypatch.setenv(f"{name.removesuffix('.json').upper()}_DATA_PATH", str(tmp_path / name))
    monkeypatch.setenv("AUTH_SECRET_KEY", "m3-end-to-end-signing-key-for-local-tests")

    with TestClient(app) as client:
        yield client, tmp_path


def staff(uid):
    return {"Authorization": f"Bearer {create_access_token(uid)}"}


def new_customer(client, email="sam@example.com", address="5 Home St"):
    created = client.post("/customers", json={"name": "Sam", "email": email,
                                               "password": "password123", "delivery_address": address})
    assert created.status_code == 201
    token = client.post("/auth/login", json={"email": email, "password": "password123"}).json()["access_token"]
    return created.json()["id"], {"Authorization": f"Bearer {token}"}


def place_order(client, customer_id, headers, items=((1, 2), (2, 1))):
    for menu_item_id, quantity in items:
        added = client.post(f"/customers/{customer_id}/cart/items",
                            json={"menu_item_id": menu_item_id, "quantity": quantity}, headers=headers)
        assert added.status_code == 200, added.text
    placed = client.post(f"/customers/{customer_id}/checkout", headers=headers)
    assert placed.status_code == 201, placed.text
    return placed.json()


def restaurant_moves(client, order_id, *statuses):
    for status in statuses:
        moved = client.patch(f"/restaurants/1/orders/{order_id}/status",
                             json={"status": status}, headers=staff(OWNER_ID))
        assert moved.status_code == 200, moved.text


def deliver(client, order_id, driver_id=7):
    admin = staff(ADMIN_ID)
    delivery = client.post("/deliveries", json={"order_id": order_id}, headers=admin)
    assert delivery.status_code == 201, delivery.text
    delivery_id = delivery.json()["id"]
    assert client.put(f"/deliveries/{delivery_id}/driver", json={"driver_id": driver_id},
                      headers=admin).status_code == 200
    assert client.patch(f"/deliveries/{delivery_id}/status", json={"status": "out_for_delivery"},
                        headers=admin).status_code == 200
    done = client.patch(f"/deliveries/{delivery_id}/status", json={"status": "completed"}, headers=admin)
    assert done.status_code == 200, done.text
    return delivery_id


def reports(client):
    admin = staff(ADMIN_ID)
    revenue = client.get("/reports/revenue-by-restaurant", headers=admin).json()
    items = client.get("/reports/most-ordered-items", headers=admin).json()
    counts = {r["status"]: r["count"] for r in client.get("/reports/order-counts-by-status", headers=admin).json()}
    return revenue, items, counts


def test_standard_fulfillment_end_to_end(e2e):
    client, _ = e2e

    # Customer browses restaurant and menu
    assert any(r["id"] == 1 for r in client.get("/restaurants").json())
    assert {m["id"] for m in client.get("/restaurants/1/menu-items").json()} == {1, 2}

    # Cart -> checkout
    customer_id, headers = new_customer(client)
    order = place_order(client, customer_id, headers)
    assert order["status"] == "placed"
    assert order["total"] == 27.0  # 2 x 10 + 1 x 5 + 2.00 fee
    assert order["delivery_address"] == "5 Home St"
    assert client.get(f"/customers/{customer_id}/cart", headers=headers).json()["items"] == []

    # Nothing counts as revenue before delivery
    revenue, _, counts = reports(client)
    assert revenue[0]["revenue"] == 0.0 and counts["placed"] == 1

    # Restaurant prepares, delivery takes over, restaurant closes it out
    restaurant_moves(client, order["id"], "preparing", "ready")
    delivery_id = deliver(client, order["id"])
    fetched = client.get(f"/customers/{customer_id}/orders/{order['id']}", headers=headers).json()
    assert fetched["status"] == "delivered"
    delivery = client.get(f"/deliveries/{delivery_id}", headers=staff(ADMIN_ID)).json()
    assert delivery == {"id": delivery_id, "order_id": order["id"], "status": "completed", "driver_id": 7}

    # Reports reflect the delivered order
    revenue, items, counts = reports(client)
    assert revenue == [{"restaurant_id": 1, "restaurant_name": "La Test", "revenue": 27.0}]
    assert [(i["menu_item_id"], i["total_quantity"]) for i in items] == [(1, 2), (2, 1)]
    assert counts["delivered"] == 1 and counts["placed"] == 0

    restaurant_moves(client, order["id"], "completed")
    revenue, _, counts = reports(client)
    assert revenue[0]["revenue"] == 27.0 and counts["completed"] == 1


def test_unavailable_item_blocks_checkout_without_partial_order(e2e):
    client, path = e2e
    customer_id, headers = new_customer(client)
    client.post(f"/customers/{customer_id}/cart/items", json={"menu_item_id": 1, "quantity": 1}, headers=headers)

    menu = json.loads((path / "menu_items.json").read_text())
    menu[0]["is_available"] = False
    (path / "menu_items.json").write_text(json.dumps(menu))

    response = client.post(f"/customers/{customer_id}/checkout", headers=headers)
    assert response.status_code in (400, 409, 422)
    assert json.loads((path / "orders.json").read_text()) == []
    assert client.get(f"/customers/{customer_id}/cart", headers=headers).json()["items"] != []


def test_price_and_address_changes_do_not_rewrite_history(e2e):
    client, path = e2e
    customer_id, headers = new_customer(client)
    first = place_order(client, customer_id, headers, items=((1, 1),))

    # Price goes up and the customer moves
    menu = json.loads((path / "menu_items.json").read_text())
    menu[0]["price"] = 15.0
    (path / "menu_items.json").write_text(json.dumps(menu))
    assert client.put("/customers/me", json={"name": "Sam", "delivery_address": "9 New Rd"},
                      headers=headers).status_code == 200

    second = place_order(client, customer_id, headers, items=((1, 1),))
    assert second["items"][0]["unit_price"] == 15.0
    assert second["delivery_address"] == "9 New Rd"

    old = client.get(f"/customers/{customer_id}/orders/{first['id']}", headers=headers).json()
    assert old["items"][0]["unit_price"] == 10.0
    assert old["total"] == 12.0
    assert old["delivery_address"] == "5 Home St"


def test_cancellation_and_invalid_transitions(e2e):
    client, _ = e2e
    customer_id, headers = new_customer(client)
    order = place_order(client, customer_id, headers)

    # Restaurant cannot skip ahead or mark delivered itself
    for bad in ("ready", "delivered", "out_for_delivery"):
        assert client.patch(f"/restaurants/1/orders/{order['id']}/status", json={"status": bad},
                            headers=staff(OWNER_ID)).status_code == 409
    # Delivery cannot be created before the order is ready
    assert client.post("/deliveries", json={"order_id": order["id"]}, headers=staff(ADMIN_ID)).status_code == 409

    cancelled = client.post(f"/customers/{customer_id}/orders/{order['id']}/cancel", headers=headers)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    # Cancelled is final
    assert client.patch(f"/restaurants/1/orders/{order['id']}/status", json={"status": "preparing"},
                        headers=staff(OWNER_ID)).status_code == 409

    revenue, items, counts = reports(client)
    assert revenue[0]["revenue"] == 0.0
    assert items == []
    assert counts["cancelled"] == 1
    history = client.get(f"/customers/{customer_id}/orders", headers=headers).json()
    assert [o["status"] for o in history] == ["cancelled"]
