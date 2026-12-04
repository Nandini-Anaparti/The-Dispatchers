"""#60 Retrieve delivery information: by an admin (by delivery ID) and by the customer
who owns the order (by order ID), including unknown ids, access rules and damaged storage.

Every test uses temporary JSON files (order_env), so real data is never touched.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.delivery_repository import DeliveryDataError, DeliveryRepository
from app.services.delivery_service import DeliveryNotFoundError, DeliveryService
from app.services.order_service import OrderService
from tests.orders.helpers import auth, move_to, place_orders


def admin():
    return auth(9)


@pytest.fixture
def pending_delivery(order_env, priced_cart):
    """A ready order (owned by customer 1) with a pending delivery and no driver yet."""
    order, = place_orders(order_env, priced_cart)
    move_to(OrderService(order_env.order_repo), order, "preparing", "ready")
    files = (order_env.path / "orders.json", order_env.path / "deliveries.json")
    with TestClient(app) as client:
        response = client.post("/deliveries", json={"order_id": order.id}, headers=admin())
        assert response.status_code == 201
        yield client, response.json(), order, files


def snapshot(files):
    return [path.read_bytes() for path in files]


# ---- Admin: GET /deliveries/{id} ----

def test_admin_gets_delivery_details(pending_delivery):
    client, delivery, order, _ = pending_delivery

    response = client.get(f"/deliveries/{delivery['id']}", headers=admin())

    assert response.status_code == 200
    assert response.json() == {
        "id": delivery["id"],
        "order_id": order.id,
        "status": "pending",
        "driver_id": None,
    }


def test_retrieved_delivery_shows_its_current_progress(pending_delivery):
    client, delivery, _, _ = pending_delivery
    url = f"/deliveries/{delivery['id']}"

    client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin())
    assert client.get(url, headers=admin()).json()["driver_id"] == 7

    client.patch(f"{url}/status", json={"status": "out_for_delivery"}, headers=admin())
    assert client.get(url, headers=admin()).json()["status"] == "out_for_delivery"

    client.patch(f"{url}/status", json={"status": "completed"}, headers=admin())
    assert client.get(url, headers=admin()).json() == {
        "id": delivery["id"],
        "order_id": delivery["order_id"],
        "status": "completed",
        "driver_id": 7,
    }


def test_retrieving_a_delivery_does_not_change_any_data(pending_delivery):
    client, delivery, order, files = pending_delivery
    before = snapshot(files)

    for _ in range(3):
        assert client.get(f"/deliveries/{delivery['id']}", headers=admin()).status_code == 200
        assert client.get(f"/customers/1/orders/{order.id}/delivery", headers=auth(1)).status_code == 200

    assert snapshot(files) == before


def test_unknown_delivery_returns_a_clear_404(pending_delivery):
    client, delivery, _, files = pending_delivery
    before = snapshot(files)
    missing = delivery["id"] + 1

    response = client.get(f"/deliveries/{missing}", headers=admin())

    assert response.status_code == 404
    assert response.json() == {"detail": f"Delivery {missing} not found"}
    assert snapshot(files) == before


@pytest.mark.parametrize("bad_id", ["0", "-1", "abc", "1.5"])
def test_invalid_delivery_id_is_rejected(pending_delivery, bad_id):
    client, _, _, _ = pending_delivery

    assert client.get(f"/deliveries/{bad_id}", headers=admin()).status_code == 422


@pytest.mark.parametrize("user", [1, 2, 5])
def test_only_admins_can_get_a_delivery_by_id(pending_delivery, user):
    client, delivery, _, _ = pending_delivery

    assert client.get(f"/deliveries/{delivery['id']}", headers=auth(user)).status_code == 403


def test_getting_a_delivery_by_id_requires_a_token(pending_delivery):
    client, delivery, _, _ = pending_delivery

    assert client.get(f"/deliveries/{delivery['id']}").status_code == 401


def test_delivery_is_still_retrievable_after_restart(pending_delivery):
    client, delivery, _, _ = pending_delivery
    url = f"/deliveries/{delivery['id']}"
    client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin())

    with TestClient(app) as restarted:
        response = restarted.get(url, headers=admin())

    assert response.status_code == 200
    assert response.json() == {**delivery, "driver_id": 7}


# ---- Customer: GET /customers/{customer_id}/orders/{order_id}/delivery ----

def test_customer_sees_the_delivery_for_their_own_order(pending_delivery):
    client, delivery, order, _ = pending_delivery

    response = client.get(f"/customers/1/orders/{order.id}/delivery", headers=auth(1))

    assert response.status_code == 200
    assert response.json() == {
        "id": delivery["id"],
        "order_id": order.id,
        "status": "pending",
        "driver_id": None,
    }


def test_customer_sees_driver_and_progress_updates(pending_delivery):
    client, delivery, order, _ = pending_delivery
    url = f"/deliveries/{delivery['id']}"
    client.put(f"{url}/driver", json={"driver_id": 7}, headers=admin())
    client.patch(f"{url}/status", json={"status": "out_for_delivery"}, headers=admin())

    body = client.get(f"/customers/1/orders/{order.id}/delivery", headers=auth(1)).json()

    assert body["status"] == "out_for_delivery"
    assert body["driver_id"] == 7


def test_order_without_a_delivery_returns_404(order_env, priced_cart):
    order, = place_orders(order_env, priced_cart)

    with TestClient(app) as client:
        response = client.get(f"/customers/1/orders/{order.id}/delivery", headers=auth(1))

    assert response.status_code == 404
    assert response.json() == {"detail": "This order does not have a delivery yet"}


def test_unknown_order_returns_404(pending_delivery):
    client, _, order, _ = pending_delivery

    response = client.get(f"/customers/1/orders/{order.id + 50}/delivery", headers=auth(1))

    assert response.status_code == 404


def test_another_customers_order_delivery_is_hidden(pending_delivery):
    client, _, order, _ = pending_delivery

    # Customer 2 asks for customer 1's order through their own URL: same 404 as an unknown order.
    assert client.get(f"/customers/2/orders/{order.id}/delivery", headers=auth(2)).status_code == 404
    # Customer 2 tries customer 1's URL: rejected before anything is read.
    assert client.get(f"/customers/1/orders/{order.id}/delivery", headers=auth(2)).status_code == 403


def test_customer_delivery_requires_a_token(pending_delivery):
    client, _, order, _ = pending_delivery

    assert client.get(f"/customers/1/orders/{order.id}/delivery").status_code == 401


# ---- Improvement: one consistent "not found" rule and clear storage errors ----

def test_service_reports_a_missing_delivery_the_same_way_in_every_operation(order_env):
    service = DeliveryService(
        DeliveryRepository(order_env.path / "deliveries.json"),
        order_env.order_repo,
    )

    with pytest.raises(DeliveryNotFoundError):
        service.get_delivery(99)
    with pytest.raises(DeliveryNotFoundError):
        service.get_delivery_for_order(99)
    with pytest.raises(DeliveryNotFoundError):
        service.assign_driver(99, 7)


@pytest.mark.parametrize("content", ["{not json", '{"id": 1}', '[{"id": "x"}]'])
def test_damaged_delivery_file_gives_a_storage_error(tmp_path, content):
    path = tmp_path / "deliveries.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(DeliveryDataError):
        DeliveryRepository(path).get_all()


@pytest.mark.parametrize("content", ["{not json", '{"id": 1}'])
def test_damaged_delivery_file_returns_503_on_both_endpoints(pending_delivery, content):
    client, delivery, order, files = pending_delivery
    files[1].write_text(content, encoding="utf-8")

    assert client.get(f"/deliveries/{delivery['id']}", headers=admin()).status_code == 503
    assert client.get(f"/customers/1/orders/{order.id}/delivery", headers=auth(1)).status_code == 503