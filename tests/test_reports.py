"""REPORT-02 most-ordered items and REPORT-03 order counts by status.

All data lives in temporary JSON files; the committed data/ files are never touched.
"""

import json

import pytest
from fastapi.testclient import TestClient

from app.core.auth import create_access_token
from app.main import app

ITEMS_URL = "/reports/most-ordered-items"
STATUS_URL = "/reports/order-counts-by-status"
ALL_STATUSES = ["placed", "preparing", "ready", "out_for_delivery", "delivered", "completed", "cancelled"]


def make_order(order_id, status, items, restaurant_id=1, minute=0):
    """items: list of (menu_item_id, name, quantity, unit_price)."""
    lines = [
        {"menu_item_id": iid, "name": name, "unit_price": price,
         "quantity": qty, "line_total": round(price * qty, 2)}
        for iid, name, qty, price in items
    ]
    subtotal = round(sum(line["line_total"] for line in lines), 2)
    return {
        "id": order_id, "customer_id": 2, "restaurant_id": restaurant_id, "items": lines,
        "subtotal": subtotal, "delivery_fee": 2.0, "total": subtotal + 2.0, "status": status,
        "created_at": f"2026-11-27T12:{minute:02d}:00+00:00",
    }


ORDERS = [
    make_order(1, "delivered", [(1, "Pizza", 3, 10.0), (2, "Salad", 1, 5.0)], minute=1),
    make_order(2, "placed", [(2, "Salad", 2, 5.0)], minute=2),
    make_order(3, "completed", [(3, "Soup", 1, 4.0)], minute=3),
    # Cancelled orders never count toward popularity.
    make_order(4, "cancelled", [(3, "Soup", 50, 4.0)], minute=4),
    make_order(5, "ready", [(4, "Taco", 3, 3.0)], restaurant_id=2, minute=5),
]


@pytest.fixture
def report_env(tmp_path, monkeypatch):
    users = [
        {"id": 1, "name": "Admin", "email": "a@x.com", "role": "admin", "password_hash": "x", "restaurant_ids": []},
        {"id": 2, "name": "Cust", "email": "c@x.com", "role": "customer", "password_hash": "x", "restaurant_ids": []},
        {"id": 3, "name": "Owner", "email": "o@x.com", "role": "restaurant owner", "password_hash": "x",
         "restaurant_ids": [1]},
    ]
    restaurants = [
        {"id": i, "name": f"R{i}", "cuisine": "Italian", "rating": 4.0, "delivery_time_minutes": 20,
         "delivery_fee": 2.0, "address": "1 St", "is_open": True}
        for i in (1, 2)
    ]
    paths = {}
    for name, records in {"users": users, "restaurants": restaurants, "orders": ORDERS, "menu_items": []}.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(records), encoding="utf-8")
        monkeypatch.setenv(f"{name.upper()}_DATA_PATH", str(path))
        paths[name] = path
    monkeypatch.setenv("AUTH_SECRET_KEY", "reports-test-signing-key-for-local-tests-only")
    with TestClient(app) as client:
        yield client, paths


def admin():
    return {"Authorization": f"Bearer {create_access_token(1)}"}


# ---------- most-ordered items ----------

def test_most_ordered_items_ranked_by_quantity_and_excludes_cancelled(report_env):
    client, paths = report_env
    before = paths["orders"].read_bytes()

    response = client.get(ITEMS_URL, headers=admin())

    assert response.status_code == 200
    body = response.json()
    quantities = {row["menu_item_id"]: (row["total_quantity"], row["order_count"]) for row in body}
    assert quantities == {
        1: (3, 1),   # Pizza
        2: (3, 2),   # Salad, across two orders
        3: (1, 1),   # Soup: the 50 in the cancelled order are ignored
        4: (3, 1),   # Taco from restaurant 2
    }
    assert body[0]["restaurant_id"] == 1 and body[0]["name"] == "Salad"
    assert paths["orders"].read_bytes() == before  # read-only


def test_ties_break_by_order_count_then_lowest_id(report_env):
    client, _ = report_env
    body = client.get(ITEMS_URL, headers=admin()).json()

    # Pizza, Salad and Taco all have 3 units. Salad was in 2 orders so it wins;
    # Pizza (id 1) beats Taco (id 4) on the lower id.
    assert [row["menu_item_id"] for row in body] == [2, 1, 4, 3]


def test_limit_caps_results_and_is_validated(report_env):
    client, _ = report_env
    assert len(client.get(ITEMS_URL, params={"limit": 2}, headers=admin()).json()) == 2
    assert client.get(ITEMS_URL, params={"limit": 0}, headers=admin()).status_code == 422


def test_item_report_keeps_matching_ids_in_different_restaurants_separate(report_env):
    client, paths = report_env
    orders = [
        make_order(1, "delivered", [(1, "Pizza", 3, 10.0)], restaurant_id=1),
        make_order(2, "ready", [(1, "Taco", 2, 3.0)], restaurant_id=2),
    ]
    paths["orders"].write_text(json.dumps(orders), encoding="utf-8")

    response = client.get(ITEMS_URL, headers=admin())

    assert response.status_code == 200
    assert [(row["restaurant_id"], row["name"], row["total_quantity"]) for row in response.json()] == [
        (1, "Pizza", 3),
        (2, "Taco", 2),
    ]


def test_item_report_uses_order_snapshot_not_current_menu(report_env):
    client, paths = report_env
    before = client.get(ITEMS_URL, headers=admin()).json()

    # The menu item is renamed and deactivated after the orders were placed.
    paths["menu_items"].write_text(json.dumps([{
        "id": 1, "restaurant_id": 1, "name": "Renamed Pizza", "price": 99.0,
        "is_available": False, "is_active": False,
    }]))

    after = client.get(ITEMS_URL, headers=admin()).json()
    assert after == before
    assert any(row["name"] == "Pizza" for row in after)


def test_item_report_empty_dataset_returns_empty_list(report_env):
    client, paths = report_env
    paths["orders"].write_text("[]")
    response = client.get(ITEMS_URL, headers=admin())
    assert response.status_code == 200
    assert response.json() == []


# ---------- order counts by status ----------

def test_order_counts_include_every_status(report_env):
    client, paths = report_env
    before = paths["orders"].read_bytes()

    response = client.get(STATUS_URL, headers=admin())

    assert response.status_code == 200
    counts = {row["status"]: row["count"] for row in response.json()}
    assert [row["status"] for row in response.json()] == ALL_STATUSES
    assert counts == {"placed": 1, "preparing": 0, "ready": 1, "out_for_delivery": 0,
                      "delivered": 1, "completed": 1, "cancelled": 1}
    assert paths["orders"].read_bytes() == before


def test_order_counts_empty_dataset_returns_zeros(report_env):
    client, paths = report_env
    paths["orders"].write_text("[]")
    body = client.get(STATUS_URL, headers=admin()).json()
    assert [row["status"] for row in body] == ALL_STATUSES
    assert all(row["count"] == 0 for row in body)


def test_duplicate_order_records_are_counted_once(report_env):
    client, paths = report_env
    orders = json.loads(paths["orders"].read_text())
    orders.append(orders[0])
    paths["orders"].write_text(json.dumps(orders))

    counts = {r["status"]: r["count"] for r in client.get(STATUS_URL, headers=admin()).json()}
    items = {r["menu_item_id"]: r["total_quantity"] for r in client.get(ITEMS_URL, headers=admin()).json()}
    assert counts["delivered"] == 1
    assert items[1] == 3


# ---------- authorization and failure ----------

@pytest.mark.parametrize("url", [ITEMS_URL, STATUS_URL])
def test_only_admins_can_view_reports(report_env, url):
    client, _ = report_env
    assert client.get(url).status_code == 401
    for user_id in (2, 3):  # customer, restaurant owner
        headers = {"Authorization": f"Bearer {create_access_token(user_id)}"}
        assert client.get(url, headers=headers).status_code == 403
    assert client.get(url, headers=admin()).status_code == 200


@pytest.mark.parametrize("url", [ITEMS_URL, STATUS_URL, "/reports/revenue-by-restaurant"])
def test_corrupt_order_file_returns_503_not_500(report_env, url):
    client, paths = report_env
    paths["orders"].write_text("{ not json")
    assert client.get(url, headers=admin()).status_code == 503


def test_item_on_two_lines_of_one_order_counts_as_one_order(report_env):
    """Regression (review on #169): order_count is per order, not per line."""
    client, paths = report_env
    paths["orders"].write_text(json.dumps([
        make_order(1, "placed", [(1, "Pizza", 2, 10.0), (1, "Pizza", 1, 10.0)]),
    ]))
    body = client.get(ITEMS_URL, headers=admin()).json()
    assert body == [{"menu_item_id": 1, "restaurant_id": 1, "name": "Pizza",
                     "total_quantity": 3, "order_count": 1}]
