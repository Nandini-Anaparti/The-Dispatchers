"""#59 Assign a driver: valid assignments, rejected assignments, and persistence.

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
def pending_delivery(order_env, priced_cart):
    """A ready order with a pending delivery and no driver yet."""
    order, = place_orders(order_env, priced_cart)
    move_to(OrderService(order_env.order_repo), order, "preparing", "ready")
    files = (order_env.path / "orders.json", order_env.path / "deliveries.json")
    with TestClient(app) as client:
        response = client.post("/deliveries", json={"order_id": order.id}, headers=admin())
        assert response.status_code == 201
        yield client, response.json(), order, files


def snapshot(files):
    return [path.read_bytes() for path in files]


def test_valid_driver_is_assigned_and_kept_after_restart(pending_delivery):
    client, delivery, order, _ = pending_delivery
    url = f"/deliveries/{delivery['id']}"

    response = client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin())

    assert response.status_code == 200
    assert response.json() == {**delivery, "driver_id": 7}
    # Assigning a driver does not dispatch: the order is still ready.
    assert client.get(f"/customers/1/orders/{order.id}", headers=auth(1)).json()["status"] == "ready"

    with TestClient(app) as restarted:
        assert restarted.get(url, headers=admin()).json()["driver_id"] == 7


def test_pending_delivery_can_be_reassigned(pending_delivery):
    client, delivery, _, _ = pending_delivery
    url = f"/deliveries/{delivery['id']}"

    client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin())
    response = client.put(f"{url}/driver", json={"driver_id": 8}, headers=admin())

    assert response.status_code == 200
    assert client.get(url, headers=admin()).json()["driver_id"] == 8


@pytest.mark.parametrize("body", [
    {"driver_id": 0},
    {"driver_id": -3},
    {"driver_id": "7"},
    {"driver_id": 1.5},
    {"driver_id": True},
    {"driver_id": None},
    {},
])
def test_invalid_driver_reference_is_rejected_and_nothing_changes(pending_delivery, body):
    client, delivery, _, files = pending_delivery
    before = snapshot(files)

    response = client.put(f"/deliveries/{delivery['id']}/driver", json=body, headers=admin())

    assert response.status_code == 422
    assert snapshot(files) == before


def test_unknown_delivery_is_rejected_and_nothing_changes(pending_delivery):
    client, delivery, _, files = pending_delivery
    before = snapshot(files)

    response = client.put(f"/deliveries/{delivery['id'] + 1}/driver", json={"driver_id": 7}, headers=admin())

    assert response.status_code == 404
    assert snapshot(files) == before


@pytest.mark.parametrize("stage", ["out_for_delivery", "completed"])
def test_driver_cannot_change_after_dispatch(pending_delivery, stage):
    client, delivery, _, files = pending_delivery
    url = f"/deliveries/{delivery['id']}"
    client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin())
    client.patch(f"{url}/status", json={"status": "out_for_delivery"}, headers=admin())
    if stage == "completed":
        client.patch(f"{url}/status", json={"status": "completed"}, headers=admin())
    before = snapshot(files)

    response = client.put(f"{url}/driver", json={"driver_id": 8}, headers=admin())

    assert response.status_code == 409
    assert snapshot(files) == before
    assert client.get(url, headers=admin()).json()["driver_id"] == 7


def test_delivery_cannot_go_out_without_a_driver(pending_delivery):
    client, delivery, order, files = pending_delivery
    before = snapshot(files)

    response = client.patch(f"/deliveries/{delivery['id']}/status",
                            json={"status": "out_for_delivery"}, headers=admin())

    assert response.status_code == 409
    assert snapshot(files) == before
    assert client.get(f"/customers/1/orders/{order.id}", headers=auth(1)).json()["status"] == "ready"


@pytest.mark.parametrize("user", [1, 2, 5])
def test_only_admins_can_assign_drivers(pending_delivery, user):
    client, delivery, _, files = pending_delivery
    before = snapshot(files)

    response = client.put(f"/deliveries/{delivery['id']}/driver", json={"driver_id": 7}, headers=auth(user))

    assert response.status_code == 403
    assert snapshot(files) == before
    