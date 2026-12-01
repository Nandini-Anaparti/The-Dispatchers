import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.repositories.cart_repository import CartRepository
from app.repositories.order_repository import OrderRepository
from tests.orders.test_customer_to_order_workflow import (
    workflow,
    sign_up_and_sign_in,
    fill_cart,
)

def test_failed_order_save_preserves_cart(workflow, monkeypatch):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    cart_path = path / "carts.json"
    orders_path = path / "orders.json"
    previous_cart = cart_path.read_bytes()
    previous_orders = orders_path.read_bytes()

    original_save = OrderRepository._save_all

    def fail_save(self, orders):
        raise OSError("Simulated order save failure")

    monkeypatch.setattr(OrderRepository, "_save_all", fail_save)

    response = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )

    assert response.status_code == 503
    assert cart_path.read_bytes() == previous_cart
    assert orders_path.read_bytes() == previous_orders

    # Restore persistence and retry normally.
    monkeypatch.setattr(OrderRepository, "_save_all", original_save)

    retry = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )

    assert retry.status_code == 201
    assert len(json.loads(orders_path.read_text())) == 1
    assert json.loads(cart_path.read_text())[0]["status"] == "checked_out"

def test_failed_cart_update_recovers_existing_order(workflow, monkeypatch):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    original_update = CartRepository.update
    calls = 0

    def fail_once(self, cart):
        nonlocal calls
        calls += 1

        if calls == 1:
            raise OSError("Simulated cart update failure")

        return original_update(self, cart)

    monkeypatch.setattr(CartRepository, "update", fail_once)

    first = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )

    assert first.status_code == 503

    saved_orders = json.loads(
        (path / "orders.json").read_text()
    )
    assert len(saved_orders) == 1

    original_order = saved_orders[0]
    cart = json.loads((path / "carts.json").read_text())[0]

    assert cart["status"] == "active"
    assert original_order["cart_id"] == cart["id"]

    cart_path = path / "carts.json"
    orders_path = path / "orders.json"
    before = cart_path.read_bytes(), orders_path.read_bytes()
    cart_url = f"/customers/{customer_id}/cart"
    for method, suffix, body in (
        ("POST", "/items", {"menu_item_id": 1, "quantity": 1}),
        ("PUT", "/items/1", {"quantity": 3}),
        ("DELETE", "/items/1", None),
        ("DELETE", "", None),
    ):
        edit = client.request(method, cart_url + suffix, json=body, headers=headers)
        assert edit.status_code == 409
        assert "Retry checkout" in edit.json()["detail"]
        assert (cart_path.read_bytes(), orders_path.read_bytes()) == before

    # Menu changes must not cause a saved order to be recreated.
    menu_path = path / "menu_items.json"
    menu = json.loads(menu_path.read_text())
    menu[0]["price"] = 100.0
    menu[0]["is_available"] = False
    menu_path.write_text(json.dumps(menu))

    retry = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )

    assert retry.status_code == 201
    assert retry.json()["id"] == original_order["id"]
    assert retry.json()["total"] == original_order["total"]

    assert len(json.loads(
        (path / "orders.json").read_text()
    )) == 1

    updated_cart = json.loads(
        (path / "carts.json").read_text()
    )[0]
    assert updated_cart["status"] == "checked_out"

    # Once checkout is recovered, edits go into a new active cart.
    added = client.post(
        f"{cart_url}/items", headers=headers,
        json={"menu_item_id": 2, "quantity": 1},
    )
    assert added.status_code == 200
    assert added.json()["id"] != original_order["cart_id"]

def test_repeated_checkout_does_not_create_duplicate(workflow):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    url = f"/customers/{customer_id}/checkout"

    first = client.post(url, headers=headers)
    second = client.post(url, headers=headers)

    assert first.status_code == 201
    assert second.status_code in (404, 409)

    orders = json.loads((path / "orders.json").read_text())
    assert len(orders) == 1
    assert orders[0]["cart_id"] is not None

def test_simultaneous_checkout_creates_one_order(workflow):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    url = f"/customers/{customer_id}/checkout"
    barrier = Barrier(2)

    def submit_checkout():
        barrier.wait()
        return client.post(url, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(
            lambda _: submit_checkout(),
            range(2),
        ))

    statuses = [response.status_code for response in responses]

    assert statuses.count(201) == 1
    assert all(status in (201, 404, 409) for status in statuses)

    orders = json.loads((path / "orders.json").read_text())
    assert len(orders) == 1

def test_saved_order_can_be_found_by_cart_after_restart(workflow):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    placed = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )
    assert placed.status_code == 201

    order = placed.json()
    repository = OrderRepository(path / "orders.json")

    reloaded = repository.get_by_cart_id(order["cart_id"])

    assert reloaded is not None
    assert reloaded.id == order["id"]

def test_old_orders_without_cart_id_remain_readable(workflow):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)
    fill_cart(client, customer_id, headers)

    placed = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )
    assert placed.status_code == 201

    orders_path = path / "orders.json"
    records = json.loads(orders_path.read_text())
    records[0].pop("cart_id", None)
    orders_path.write_text(json.dumps(records))

    response = client.get(
        f"/customers/{customer_id}/orders/{placed.json()['id']}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["cart_id"] is None
