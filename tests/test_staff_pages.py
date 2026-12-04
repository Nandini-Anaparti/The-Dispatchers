"""Frontend for order management, deliveries and reports (M3 review request)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.core.auth import create_access_token
from app.main import app


@pytest.mark.parametrize("page", ["restaurant-orders.html", "reports.html", "staff.js",
                                  "restaurant-orders.js", "reports.js"])
def test_staff_pages_are_served(page):
    with TestClient(app) as client:
        assert client.get("/frontend/" + page).status_code == 200


@pytest.fixture
def delivery_env(tmp_path, monkeypatch):
    order = {"id": 1, "customer_id": 2, "restaurant_id": 1, "subtotal": 10.0,
             "items": [{"menu_item_id": 1, "name": "Pizza", "unit_price": 10.0, "quantity": 1, "line_total": 10.0}],
             "delivery_fee": 2.0, "total": 12.0, "status": "ready",
             "created_at": "2026-12-01T12:00:00+00:00"}
    files = {
        "users": [{"id": 1, "name": "A", "email": "a@example.com", "role": "admin",
                   "password_hash": "x", "restaurant_ids": []}],
        "orders": [order], "deliveries": [],
    }
    for name, records in files.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(records))
        monkeypatch.setenv(f"{name.upper()}_DATA_PATH", str(path))
    monkeypatch.setenv("AUTH_SECRET_KEY", "staff-pages-test-signing-key-for-tests")
    with TestClient(app) as client:
        yield client


def test_delivery_lookup_by_order_for_admin_page(delivery_env):
    client = delivery_env
    admin = {"Authorization": f"Bearer {create_access_token(1)}"}

    assert client.get("/deliveries/order/1", headers=admin).status_code == 404
    created = client.post("/deliveries", json={"order_id": 1}, headers=admin).json()

    found = client.get("/deliveries/order/1", headers=admin)
    assert found.status_code == 200
    assert found.json() == created
    assert client.get("/deliveries/order/1").status_code == 401
