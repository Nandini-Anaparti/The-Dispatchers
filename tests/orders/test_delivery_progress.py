"""#61 Update delivery progress: dispatching a delivery, rejected changes, and persistence.

Every test uses temporary JSON files (order_env), so real data is never touched.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.delivery_service import DELIVERY_TRANSITIONS
from app.services.order_lifecycle import require_order_transition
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


def order_status(client, order):
    return client.get(f"/customers/1/orders/{order.id}", headers=auth(1)).json()["status"]


def dispatch(client, delivery, user=None):
    return client.patch(f"/deliveries/{delivery['id']}/status",
                        json={"status": "out_for_delivery"}, headers=user or admin())


def test_assigned_delivery_goes_out_for_delivery_and_the_order_follows(pending_delivery):
    client, delivery, order, _ = pending_delivery
    client.put(f"/deliveries/{delivery['id']}/driver", json={"driver_id": 7}, headers=admin())

    response = dispatch(client, delivery)

    assert response.status_code == 200
    assert response.json() == {**delivery, "driver_id": 7, "status": "out_for_delivery"}
    assert order_status(client, order) == "out_for_delivery"


def test_progress_is_kept_after_restart(pending_delivery):
    client, delivery, order, _ = pending_delivery
    url = f"/deliveries/{delivery['id']}"
    client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin())
    dispatch(client, delivery)

    with TestClient(app) as restarted:
        assert restarted.get(url, headers=admin()).json()["status"] == "out_for_delivery"
        assert order_status(restarted, order) == "out_for_delivery"


def test_delivery_without_a_driver_cannot_go_out(pending_delivery):
    client, delivery, order, files = pending_delivery
    before = snapshot(files)

    response = dispatch(client, delivery)

    assert response.status_code == 409
    assert response.json() == {"detail": "Assign a driver before dispatch"}
    assert snapshot(files) == before
    assert order_status(client, order) == "ready"


def test_progress_cannot_skip_a_step(pending_delivery):
    client, delivery, _, files = pending_delivery
    client.put(f"/deliveries/{delivery['id']}/driver", json={"driver_id": 7}, headers=admin())
    before = snapshot(files)

    response = client.patch(f"/deliveries/{delivery['id']}/status",
                            json={"status": "completed"}, headers=admin())

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Cannot change delivery status from pending to completed"
    }
    assert snapshot(files) == before


def test_dispatching_twice_is_rejected_and_changes_nothing(pending_delivery):
    client, delivery, _, files = pending_delivery
    client.put(f"/deliveries/{delivery['id']}/driver", json={"driver_id": 7}, headers=admin())
    dispatch(client, delivery)
    before = snapshot(files)

    response = dispatch(client, delivery)

    assert response.status_code == 409
    assert snapshot(files) == before


def test_progress_cannot_go_backwards(pending_delivery):
    client, delivery, order, files = pending_delivery
    url = f"/deliveries/{delivery['id']}"
    client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin())
    dispatch(client, delivery)
    client.patch(f"{url}/status", json={"status": "completed"}, headers=admin())
    before = snapshot(files)

    response = dispatch(client, delivery)

    assert response.status_code == 409
    assert snapshot(files) == before
    assert order_status(client, order) == "delivered"


@pytest.mark.parametrize("body", [
    {"status": "pending"},
    {"status": "delivered"},
    {"status": "cancelled"},
    {"status": ""},
    {"status": None},
    {},
])
def test_unknown_progress_values_are_rejected_and_nothing_changes(pending_delivery, body):
    client, delivery, _, files = pending_delivery
    client.put(f"/deliveries/{delivery['id']}/driver", json={"driver_id": 7}, headers=admin())
    before = snapshot(files)

    response = client.patch(f"/deliveries/{delivery['id']}/status", json=body, headers=admin())

    assert response.status_code == 422
    assert snapshot(files) == before


def test_unknown_delivery_is_rejected_and_nothing_changes(pending_delivery):
    client, delivery, _, files = pending_delivery
    before = snapshot(files)

    response = client.patch(f"/deliveries/{delivery['id'] + 1}/status",
                            json={"status": "out_for_delivery"}, headers=admin())

    assert response.status_code == 404
    assert snapshot(files) == before


@pytest.mark.parametrize("user", [1, 2, 5])
def test_only_admins_can_update_progress(pending_delivery, user):
    client, delivery, order, files = pending_delivery
    client.put(f"/deliveries/{delivery['id']}/driver", json={"driver_id": 7}, headers=admin())
    before = snapshot(files)

    assert dispatch(client, delivery, user=auth(user)).status_code == 403
    assert snapshot(files) == before
    assert order_status(client, order) == "ready"


def test_updating_progress_requires_a_token(pending_delivery):
    client, delivery, _, files = pending_delivery
    before = snapshot(files)

    response = client.patch(f"/deliveries/{delivery['id']}/status",
                            json={"status": "out_for_delivery"})

    assert response.status_code == 401
    assert snapshot(files) == before


# ---- Improvement: the allowed changes live in one table ----

def test_the_transition_table_lists_exactly_the_two_allowed_changes():
    assert DELIVERY_TRANSITIONS == {
        ("pending", "out_for_delivery"): "out_for_delivery",
        ("out_for_delivery", "completed"): "delivered",
    }


@pytest.mark.parametrize("change, target", list(DELIVERY_TRANSITIONS.items()))
def test_every_delivery_change_matches_an_allowed_order_change(change, target):
    delivery_status, _ = change
    order_before = "ready" if delivery_status == "pending" else "out_for_delivery"

    # Raises if the order lifecycle would not accept this delivery-driven change.
    require_order_transition(order_before, target, delivery_transition=True)
    