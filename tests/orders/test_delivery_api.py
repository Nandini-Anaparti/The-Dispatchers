from concurrent.futures import ThreadPoolExecutor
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
        assert delivery == {"id": 1, "order_id": order.id, "status": "pending"}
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
