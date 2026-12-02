
import json

from fastapi.testclient import TestClient

from app.main import app
from app.repositories.cart_repository import CartRepository
from app.repositories.order_repository import OrderRepository

from tests.orders.test_customer_to_order_workflow import (
    workflow,
    sign_up_and_sign_in,
    fill_cart,
)

def test_address_and_order_details_remain_unchanged(workflow):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    checkout_url = f"/customers/{customer_id}/checkout"

    first = client.post(checkout_url, headers=headers)
    assert first.status_code == 201

    original = first.json()
    assert original["delivery_address"] == "5 Home St"

    # Change the customer's address.
    updated = client.put(
        "/customers/me",
        headers=headers,
        json={
            "name": "Sam",
            "delivery_address": "9 New St",
        },
    )
    assert updated.status_code == 200

    # Change the menu after the order has been placed.
    menu_path = path / "menu_items.json"
    menu = json.loads(menu_path.read_text())

    menu[0].update({
        "name": "Updated Item",
        "price": 90.0,
        "is_available": False,
    })

    menu_path.write_text(json.dumps(menu))

    orders_path = path / "orders.json"
    saved_before = orders_path.read_bytes()

    previous = client.get(
        f"/customers/{customer_id}/orders/{original['id']}",
        headers=headers,
    )

    assert previous.status_code == 200

    saved_order = previous.json()

    assert saved_order["delivery_address"] == "5 Home St"
    assert saved_order["items"] == original["items"]
    assert saved_order["total"] == original["total"]
    assert saved_order["cart_id"] == original["cart_id"]

    # Reading order history must not modify JSON.
    assert orders_path.read_bytes() == saved_before

    # The customer can place another order with the new details.
    menu[0]["is_available"] = True
    menu_path.write_text(json.dumps(menu))

    fill_cart(client, customer_id, headers)

    second = client.post(checkout_url, headers=headers)
    assert second.status_code == 201

    new_order = second.json()

    assert new_order["id"] != original["id"]
    assert new_order["delivery_address"] == "9 New St"
    assert new_order["items"][0]["unit_price"] == 90.0

    # The earlier order still has its original information.
    previous_again = client.get(
        f"/customers/{customer_id}/orders/{original['id']}",
        headers=headers,
    )

    assert previous_again.status_code == 200
    assert previous_again.json() == original

def test_orders_without_new_m3_fields_still_load(workflow):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    placed = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )
    assert placed.status_code == 201

    original = placed.json()

    # Simulate an order saved before the M3 schema changes.
    orders_path = path / "orders.json"
    records = json.loads(orders_path.read_text())

    records[0].pop("delivery_address", None)
    records[0].pop("cart_id", None)

    orders_path.write_text(json.dumps(records))

    # Verify old orders still load after restarting the app.
    with TestClient(app) as restarted:
        detail = restarted.get(
            f"/customers/{customer_id}/orders/{original['id']}",
            headers=headers,
        )

        history = restarted.get(
            f"/customers/{customer_id}/orders",
            headers=headers,
        )

    assert detail.status_code == 200
    assert history.status_code == 200

    old_order = detail.json()

    assert old_order["delivery_address"] is None
    assert old_order["cart_id"] is None
    assert old_order["items"] == original["items"]
    assert old_order["total"] == original["total"]
    assert history.json()[0] == old_order

def test_order_save_failure_keeps_cart_and_allows_retry(
    workflow, monkeypatch
):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    cart_path = path / "carts.json"
    orders_path = path / "orders.json"

    original_cart = cart_path.read_bytes()
    original_orders = orders_path.read_bytes()

    # Simulate a failure while saving an order.
    with monkeypatch.context() as patcher:

        def fail_save(self, orders):
            raise OSError("Simulated order save failure")

        patcher.setattr(
            OrderRepository,
            "_save_all",
            fail_save,
        )

        failed = client.post(
            f"/customers/{customer_id}/checkout",
            headers=headers,
        )

    assert failed.status_code == 503
    assert cart_path.read_bytes() == original_cart
    assert orders_path.read_bytes() == original_orders

    # Try again after the save failure is removed.
    retry = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )

    assert retry.status_code == 201
    assert retry.json()["delivery_address"] == "5 Home St"

    saved_orders = json.loads(orders_path.read_text())
    assert len(saved_orders) == 1

    saved_cart = json.loads(cart_path.read_text())[0]
    assert saved_cart["status"] == "checked_out"

def test_checkout_recovery_preserves_original_order_snapshot(
    workflow, monkeypatch
):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    checkout_url = f"/customers/{customer_id}/checkout"

    # Simulate the cart update failing after the order is saved.
    with monkeypatch.context() as patcher:

        def fail_update(self, cart):
            raise OSError("Simulated cart update failure")

        patcher.setattr(
            CartRepository,
            "update",
            fail_update,
        )

        first = client.post(checkout_url, headers=headers)

    assert first.status_code == 503

    orders_path = path / "orders.json"
    original_orders = json.loads(orders_path.read_text())

    assert len(original_orders) == 1

    original = original_orders[0]
    assert original["delivery_address"] == "5 Home St"

    # The customer changes their profile after the order was saved.
    updated = client.put(
        "/customers/me",
        headers=headers,
        json={
            "name": "Sam",
            "delivery_address": "9 New St",
        },
    )
    assert updated.status_code == 200

    # The menu also changes before checkout is retried.
    menu_path = path / "menu_items.json"
    menu = json.loads(menu_path.read_text())

    menu[0].update({
        "name": "Different Name",
        "price": 100.0,
        "is_available": False,
    })

    menu_path.write_text(json.dumps(menu))

    retry = client.post(checkout_url, headers=headers)

    assert retry.status_code == 201

    recovered = retry.json()

    assert recovered["id"] == original["id"]
    assert recovered["cart_id"] == original["cart_id"]
    assert recovered["delivery_address"] == "5 Home St"
    assert recovered["items"] == original["items"]
    assert recovered["total"] == original["total"]

    # No new order was created.
    assert json.loads(orders_path.read_text()) == original_orders

    saved_cart = json.loads(
        (path / "carts.json").read_text()
    )[0]

    assert saved_cart["status"] == "checked_out"