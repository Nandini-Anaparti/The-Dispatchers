from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.order_service import OrderService
from tests.orders.helpers import auth, move_to, place_orders


@pytest.fixture
def delivery_path(order_env, monkeypatch):
    path = order_env.path / "deliveries.json"
    monkeypatch.setenv("DELIVERIES_DATA_PATH", str(path))
    return path


def test_delivery_is_retrievable_after_restart(order_env, priced_cart, delivery_path):
    order, = place_orders(order_env, priced_cart)
    service = OrderService(order_env.order_repo)
    move_to(service, order, "preparing", "ready")
    orders_path = order_env.path / "orders.json"
    orders_before = orders_path.read_bytes()

    with TestClient(app) as client:
        response = client.post("/deliveries", json={"order_id": order.id}, headers=auth(9))
        assert response.status_code == 201
        delivery = response.json()
        assert delivery == {"id": 1, "order_id": order.id, "status": "pending", "driver_id": None}
        assert orders_path.read_bytes() == orders_before

    with TestClient(app) as restarted:
        response = restarted.get(f"/deliveries/{delivery['id']}", headers=auth(9))
        assert response.status_code == 200
        assert response.json() == delivery


def test_rejected_delivery_requests_leave_data_unchanged(
    order_env, priced_cart, delivery_path,
):
    order, = place_orders(order_env, priced_cart)
    orders_path = order_env.path / "orders.json"
    orders_before = orders_path.read_bytes()
    delivery_path.write_text("[]", encoding="utf-8")
    deliveries_before = delivery_path.read_bytes()

    with TestClient(app) as client:
        for headers, order_id, status in [
            ({}, order.id, 401),
            (auth(1), order.id, 403),
            (auth(5), order.id, 403),
            (auth(9), order.id, 409),
            (auth(9), order.id + 1, 404),
            (auth(9), 0, 422),
        ]:
            result = client.post("/deliveries", json={"order_id": order_id}, headers=headers)
            assert result.status_code == status
            assert delivery_path.read_bytes() == deliveries_before
            assert orders_path.read_bytes() == orders_before

        assert client.get("/deliveries/1", headers=auth(1)).status_code == 403
        assert client.get("/deliveries/1", headers=auth(9)).status_code == 404


def test_simultaneous_requests_create_one_delivery(order_env, priced_cart, delivery_path):
    order, = place_orders(order_env, priced_cart)
    move_to(OrderService(order_env.order_repo), order, "preparing", "ready")
    barrier = Barrier(2)
    headers = auth(9)

    def create_delivery():
        with TestClient(app) as client:
            barrier.wait(timeout=5)
            return client.post("/deliveries", json={"order_id": order.id}, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as executor:
        requests = [executor.submit(create_delivery) for _ in range(2)]
        assert sorted(request.result().status_code for request in requests) == [201, 409]

    with TestClient(app) as client:
        assert client.get("/deliveries/1", headers=headers).status_code == 200
        assert client.get("/deliveries/2", headers=headers).status_code == 404


def test_delivery_progress_drives_order_status_across_restart(
    order_env, priced_cart, delivery_path,
):
    order, = place_orders(order_env, priced_cart)
    move_to(OrderService(order_env.order_repo), order, "preparing", "ready")
    order_status_url = f"/restaurants/1/orders/{order.id}/status"
    customer_order_url = f"/customers/1/orders/{order.id}"
    orders_path = order_env.path / "orders.json"
    admin, owner, customer = auth(9), auth(5), auth(1)

    with TestClient(app) as client:
        delivery = client.post("/deliveries", json={"order_id": order.id}, headers=admin)
        assert delivery.status_code == 201
        delivery_url = f"/deliveries/{delivery.json()['id']}"
        progress_url = f"{delivery_url}/status"
        before = orders_path.read_bytes(), delivery_path.read_bytes()

        for status in ["out_for_delivery", "delivered"]:
            assert client.patch(order_status_url, json={"status": status}, headers=owner).status_code == 409
        for status in ["out_for_delivery", "completed"]:
            assert client.patch(progress_url, json={"status": status}, headers=admin).status_code == 409
        assert (orders_path.read_bytes(), delivery_path.read_bytes()) == before

        assignment = client.put(f"{delivery_url}/driver", json={"driver_id": 42}, headers=admin)
        assert assignment.status_code == 200
        assert assignment.json()["driver_id"] == 42
        assert client.get(customer_order_url, headers=customer).json()["status"] == "ready"

    with TestClient(app) as restarted:
        assert restarted.get(delivery_url, headers=admin).json()["driver_id"] == 42
        dispatch = restarted.patch(progress_url, json={"status": "out_for_delivery"}, headers=admin)
        assert dispatch.status_code == 200
        assert restarted.get(customer_order_url, headers=customer).json()["status"] == "out_for_delivery"
        assert restarted.patch(order_status_url, json={"status": "delivered"}, headers=owner).status_code == 409
        completed = restarted.patch(progress_url, json={"status": "completed"}, headers=admin)
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"

    with TestClient(app) as restarted:
        assert restarted.get(delivery_url, headers=admin).json()["status"] == "completed"
        order_response = restarted.get(customer_order_url, headers=customer)
        assert order_response.json()["status"] == "delivered"
        assert "delivery_progress" not in order_response.json()
        completed_order = restarted.patch(order_status_url, json={"status": "completed"}, headers=owner)
        assert completed_order.status_code == 200
        assert restarted.get(delivery_url, headers=admin).json()["status"] == "completed"


def test_failed_completion_leaves_both_states_unchanged(
    order_env, priced_cart, delivery_path, monkeypatch,
):
    order, = place_orders(order_env, priced_cart)
    move_to(OrderService(order_env.order_repo), order, "preparing", "ready")
    orders_path = order_env.path / "orders.json"
    original_replace = Path.replace

    def fail_order_replace(self, target):
        if target == orders_path:
            raise OSError("Simulated failure to replace orders file")
        return original_replace(self, target)

    headers = auth(9)
    with TestClient(app) as client:
        delivery = client.post("/deliveries", json={"order_id": order.id}, headers=headers).json()
        delivery_url = f"/deliveries/{delivery['id']}"
        assert client.put(f"{delivery_url}/driver", json={"driver_id": 42}, headers=headers).status_code == 200
        progress_url = f"{delivery_url}/status"
        assert client.patch(progress_url, json={"status": "out_for_delivery"}, headers=headers).status_code == 200
        before = orders_path.read_bytes(), delivery_path.read_bytes()
        with monkeypatch.context() as failure:
            failure.setattr(Path, "replace", fail_order_replace)
            response = client.patch(progress_url, json={"status": "completed"}, headers=headers)
            assert response.status_code == 503
        assert (orders_path.read_bytes(), delivery_path.read_bytes()) == before

    with TestClient(app) as restarted:
        assert restarted.get(delivery_url, headers=headers).json()["status"] == "out_for_delivery"
        order_url = f"/customers/1/orders/{order.id}"
        assert restarted.get(order_url, headers=auth(1)).json()["status"] == "out_for_delivery"
        assert restarted.patch(progress_url, json={"status": "completed"}, headers=headers).status_code == 200
        assert restarted.get(order_url, headers=auth(1)).json()["status"] == "delivered"
