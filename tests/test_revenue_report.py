import json

import pytest
from fastapi.testclient import TestClient

from app.core.auth import create_access_token
from app.main import app

REPORT_URL = "/reports/revenue-by-restaurant"

def make_order(order_id, restaurant_id, status, total):
    fee = 2.0
    subtotal = total - fee

    return {
        "id": order_id,
        "customer_id": 2,
        "restaurant_id": restaurant_id,
        "items": [{
            "menu_item_id": 1,
            "name": "Test Item",
            "unit_price": subtotal,
            "quantity": 1,
            "line_total": subtotal,
        }],
        "subtotal": subtotal,
        "delivery_fee": fee,
        "total": total,
        "status": status,
        "created_at": "2026-11-27T12:00:00+00:00",
    }

@pytest.fixture
def report_client(tmp_path, monkeypatch):
    restaurants = [
        {
            "id": i,
            "name": f"Restaurant {i}",
            "cuisine": "Italian",
            "rating": 4.0,
            "delivery_time_minutes": 20,
            "delivery_fee": 2.0,
            "address": "1 Test St",
            "is_open": True,
        }
        for i in range(1, 4)
    ]

    users = [
        {
            "id": i,
            "name": f"User {i}",
            "email": f"user{i}@example.com",
            "role": role,
            "password_hash": "test-hash",
            "restaurant_ids": [],
        }
        for i, role in [
            (1, "admin"),
            (2, "customer"),
            (3, "restaurant owner"),
        ]
    ]

    orders = [
        make_order(1, 1, "delivered", 22.0),
        make_order(2, 1, "completed", 12.0),
        make_order(3, 1, "placed", 40.0),
        make_order(4, 2, "delivered", 8.0),
        make_order(5, 2, "cancelled", 99.0),
        make_order(6, 2, "preparing", 50.0),
        make_order(7, 2, "ready", 30.0),
    ]

    paths = {}

    for name, records in {
        "restaurants": restaurants,
        "users": users,
        "orders": orders,
        "menu_items": [],
    }.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(records), encoding="utf-8")
        monkeypatch.setenv(
            f"{name.upper()}_DATA_PATH",
            str(path),
        )
        paths[name] = path
    
    monkeypatch.setenv(
        "AUTH_SECRET_KEY",
        "revenue-report-test-secret-key-for-testing-2026",
    )

    with TestClient(app) as client:
        yield client, paths

def auth_headers(user_id):
    return {
        "Authorization": f"Bearer {create_access_token(user_id)}"
    }

def test_admin_can_view_revenue_by_restaurant(report_client):
    client, paths = report_client
    before = paths["orders"].read_bytes()

    response = client.get(
        REPORT_URL,
        headers=auth_headers(1),
    )

    assert response.status_code == 200
    assert response.json() == [
        {
            "restaurant_id": 1,
            "restaurant_name": "Restaurant 1",
            "revenue": 34.0,
        },
        {
            "restaurant_id": 2,
            "restaurant_name": "Restaurant 2",
            "revenue": 8.0,
        },
        {
            "restaurant_id": 3,
            "restaurant_name": "Restaurant 3",
            "revenue": 0.0,
        },
    ]

    assert paths["orders"].read_bytes() == before

def test_only_admins_can_access_report(report_client):
    client, _ = report_client

    assert client.get(REPORT_URL).status_code == 401

    assert client.get(
        REPORT_URL,
        headers=auth_headers(2),
    ).status_code == 403

    assert client.get(
        REPORT_URL,
        headers=auth_headers(3),
    ).status_code == 403

    assert client.get(
        REPORT_URL,
        headers=auth_headers(1),
    ).status_code == 200

def test_menu_price_changes_do_not_affect_revenue(report_client):
    client, paths = report_client

    before = client.get(
        REPORT_URL,
        headers=auth_headers(1),
    ).json()

    paths["menu_items"].write_text(
        json.dumps([{
            "id": 1,
            "restaurant_id": 1,
            "name": "Test Item",
            "price": 500.0,
            "is_available": True,
            "is_active": True,
        }])
    )

    after = client.get(
        REPORT_URL,
        headers=auth_headers(1),
    ).json()

    assert after == before

def test_duplicate_order_is_not_counted_twice(report_client):
    client, paths = report_client
    orders = json.loads(paths["orders"].read_text())

    orders.append(orders[0].copy())
    paths["orders"].write_text(json.dumps(orders))

    response = client.get(
        REPORT_URL,
        headers=auth_headers(1),
    )

    assert response.status_code == 200
    assert response.json()[0]["revenue"] == 34.0

def test_empty_orders_return_zero_revenue(report_client):
    client, paths = report_client
    paths["orders"].write_text("[]")

    response = client.get(
        REPORT_URL,
        headers=auth_headers(1),
    )

    assert response.status_code == 200
    assert len(response.json()) == 3
    assert all(
        restaurant["revenue"] == 0
        for restaurant in response.json()
    )