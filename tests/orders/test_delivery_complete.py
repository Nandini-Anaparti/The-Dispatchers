"""#62 Complete a delivery: completion, rejected completions, and the order it delivers.

Every test uses temporary JSON files (order_env), so real data is never touched.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.order_service import OrderService
from tests.orders.helpers import auth, move_to, place_orders


def admin():
    return auth(9)


@pytest.fixture
def out_for_delivery(order_env, priced_cart):
    """A delivery that has a driver and is out for delivery (its order is out for delivery too)."""
    order, = place_orders(order_env, priced_cart)
    move_to(OrderService(order_env.order_repo), order, "preparing", "ready")
    files = (order_env.path / "orders.json", order_env.path / "deliveries.json")
    with TestClient(app) as client:
        delivery = client.post("/deliveries", json={"order_id": order.id}, headers=admin()).json()
        url = f"/deliveries/{delivery['id']}"
        assert client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin()).status_code == 200
        assert client.patch(f"{url}/status", json={"status": "out_for_delivery"},
                            headers=admin()).status_code == 200
        yield client, url, order, files


def snapshot(files):
    return [path.read_bytes() for path in files]


def complete(client, url, user=None):
    return client.patch(f"{url}/status", json={"status": "completed"}, headers=user or admin())


def customer_order(client, order):
    return client.get(f"/customers/1/orders/{order.id}", headers=auth(1)).json()


def test_completing_a_delivery_delivers_the_order(out_for_delivery):
    client, url, order, _ = out_for_delivery

    response = complete(client, url)

    assert response.status_code == 200
    assert response.json() == {"id": 1, "order_id": order.id, "status": "completed", "driver_id": 7}
    assert customer_order(client, order)["status"] == "delivered"


def test_completion_is_kept_after_restart(out_for_delivery):
    client, url, order, _ = out_for_delivery
    complete(client, url)

    with TestClient(app) as restarted:
        assert restarted.get(url, headers=admin()).json()["status"] == "completed"
        assert customer_order(restarted, order)["status"] == "delivered"


def test_customer_sees_the_completed_delivery(out_for_delivery):
    client, url, order, _ = out_for_delivery
    complete(client, url)

    response = client.get(f"/customers/1/orders/{order.id}/delivery", headers=auth(1))

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["driver_id"] == 7


def test_completing_does_not_change_what_the_customer_ordered(out_for_delivery):
    client, url, order, _ = out_for_delivery
    before = customer_order(client, order)

    complete(client, url)
    after = customer_order(client, order)

    assert {**after, "status": before["status"]} == before


def test_a_delivered_order_can_then_be_completed_by_its_restaurant(out_for_delivery):
    client, url, order, _ = out_for_delivery
    complete(client, url)

    response = client.patch(f"/restaurants/1/orders/{order.id}/status",
                            json={"status": "completed"}, headers=auth(5))

    assert response.status_code == 200
    assert client.get(url, headers=admin()).json()["status"] == "completed"


def test_completing_twice_gives_a_clear_conflict_and_changes_nothing(out_for_delivery):
    client, url, _, files = out_for_delivery
    complete(client, url)
    before = snapshot(files)

    response = complete(client, url)

    assert response.status_code == 409
    assert response.json() == {"detail": "Delivery is already completed"}
    assert snapshot(files) == before


def test_a_pending_delivery_cannot_be_completed(order_env, priced_cart):
    order, = place_orders(order_env, priced_cart)
    move_to(OrderService(order_env.order_repo), order, "preparing", "ready")
    files = (order_env.path / "orders.json", order_env.path / "deliveries.json")

    with TestClient(app) as client:
        client.post("/deliveries", json={"order_id": order.id}, headers=admin())
        before = snapshot(files)

        response = complete(client, "/deliveries/1")

        assert response.status_code == 409
        assert snapshot(files) == before
        assert customer_order(client, order)["status"] == "ready"


def test_a_completed_delivery_cannot_change_driver_or_go_back(out_for_delivery):
    client, url, _, files = out_for_delivery
    complete(client, url)
    before = snapshot(files)

    assert client.put(f"{url}/driver", json={"driver_id": 8}, headers=admin()).status_code == 409
    back = client.patch(f"{url}/status", json={"status": "out_for_delivery"}, headers=admin())
    assert back.status_code == 409
    assert snapshot(files) == before
    assert client.get(url, headers=admin()).json()["driver_id"] == 7


def test_unknown_delivery_cannot_be_completed(out_for_delivery):
    client, _, _, files = out_for_delivery
    before = snapshot(files)

    assert complete(client, "/deliveries/99").status_code == 404
    assert snapshot(files) == before


@pytest.mark.parametrize("user", [1, 2, 5])
def test_only_admins_can_complete_a_delivery(out_for_delivery, user):
    client, url, order, files = out_for_delivery
    before = snapshot(files)

    assert complete(client, url, user=auth(user)).status_code == 403
    assert snapshot(files) == before
    assert customer_order(client, order)["status"] == "out_for_delivery"


def test_completing_a_delivery_requires_a_token(out_for_delivery):
    client, url, _, files = out_for_delivery
    before = snapshot(files)

    assert client.patch(f"{url}/status", json={"status": "completed"}).status_code == 401
    assert snapshot(files) == before


def test_the_order_cannot_be_delivered_without_completing_the_delivery(out_for_delivery):
    client, url, order, files = out_for_delivery
    before = snapshot(files)

    response = client.patch(f"/restaurants/1/orders/{order.id}/status",
                            json={"status": "delivered"}, headers=auth(5))

    assert response.status_code == 409
    assert snapshot(files) == before
    assert client.get(url, headers=admin()).json()["status"] == "out_for_delivery"