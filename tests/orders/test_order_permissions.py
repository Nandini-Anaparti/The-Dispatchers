import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.order_service import OrderService
from tests.orders.helpers import auth, move_to, place_orders


@pytest.fixture
def managed_orders(order_env, priced_cart, monkeypatch):
    own, cancelled, completed = place_orders(order_env, priced_cart, count=3)
    other, = place_orders(order_env, priced_cart, customer_id=2)
    deliveries_path = order_env.path / "deliveries.json"
    monkeypatch.setenv("DELIVERIES_DATA_PATH", str(deliveries_path))
    service = OrderService(order_env.order_repo)
    move_to(service, cancelled, "cancelled")
    move_to(service, completed, "preparing", "ready", "delivered", "completed")
    move_to(service, other, "preparing", "ready")
    with TestClient(app) as client:
        response = client.post("/deliveries", json={"order_id": other.id}, headers=auth(9))
        assert response.status_code == 201
        yield client, {
            "own": own.id, "other": other.id, "cancelled": cancelled.id,
            "completed": completed.id, "delivery": response.json()["id"],
        }, (order_env.path / "orders.json", deliveries_path)


def test_protected_operations_require_authentication(managed_orders):
    client, ids, files = managed_orders
    before = [path.read_bytes() for path in files]
    operations = [
        ("GET", "/customers/1/orders", None),
        ("GET", f"/customers/1/orders/{ids['own']}", None),
        ("POST", f"/customers/1/orders/{ids['own']}/cancel", None),
        ("GET", "/restaurants/1/orders", None),
        ("PATCH", f"/restaurants/1/orders/{ids['own']}/status", {"status": "preparing"}),
        ("POST", "/deliveries", {"order_id": ids["other"]}),
        ("GET", f"/deliveries/{ids['delivery']}", None),
        ("PUT", f"/deliveries/{ids['delivery']}/driver", {"driver_id": 42}),
        ("PATCH", f"/deliveries/{ids['delivery']}/status", {"status": "out_for_delivery"}),
    ]
    for method, url, body in operations:
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            response = client.request(method, url, json=body, headers=headers)
            assert response.status_code == 401, (method, url)
            assert [path.read_bytes() for path in files] == before


def test_order_and_delivery_roles_do_not_cross_account_boundaries(managed_orders):
    client, ids, files = managed_orders
    before = [path.read_bytes() for path in files]
    delivery_url = f"/deliveries/{ids['delivery']}"
    operations = [
        ("GET", f"/customers/1/orders/{ids['other']}", None, 1, 404),
        ("POST", f"/customers/1/orders/{ids['other']}/cancel", None, 1, 404),
        ("POST", f"/customers/2/orders/{ids['other']}/cancel", None, 1, 403),
        ("GET", "/customers/1/orders", None, 9, 403),
        ("GET", "/restaurants/1/orders", None, 6, 403),
        ("PATCH", f"/restaurants/1/orders/{ids['own']}/status", {"status": "preparing"}, 6, 403),
        ("PATCH", f"/restaurants/2/orders/{ids['own']}/status", {"status": "preparing"}, 6, 404),
    ]
    for user in (1, 5, 6):
        operations.extend([
            ("GET", delivery_url, None, user, 403),
            ("POST", "/deliveries", {"order_id": ids["other"]}, user, 403),
            ("PUT", f"{delivery_url}/driver", {"driver_id": 42}, user, 403),
            ("PATCH", f"{delivery_url}/status", {"status": "out_for_delivery"}, user, 403),
        ])
    for method, url, body, user, expected in operations:
        response = client.request(method, url, json=body, headers=auth(user))
        assert response.status_code == expected, (method, url, user)
        assert [path.read_bytes() for path in files] == before


def test_terminal_orders_cannot_resume_fulfillment(managed_orders):
    client, ids, files = managed_orders
    before = [path.read_bytes() for path in files]
    for order_id in (ids["cancelled"], ids["completed"]):
        for status in ("placed", "preparing", "ready", "out_for_delivery", "delivered"):
            response = client.patch(
                f"/restaurants/1/orders/{order_id}/status",
                headers=auth(5),
                json={"status": status},
            )
            assert response.status_code == 409
            assert [path.read_bytes() for path in files] == before

        assert client.post(f"/customers/1/orders/{order_id}/cancel", headers=auth(1)).status_code == 409
        assert client.post("/deliveries", headers=auth(9), json={"order_id": order_id}).status_code == 409
        assert [path.read_bytes() for path in files] == before
