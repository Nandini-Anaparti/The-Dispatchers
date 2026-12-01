import json

from fastapi.testclient import TestClient

from app.main import app
from tests.orders.test_customer_to_order_workflow import (
    workflow,
    sign_up_and_sign_in,
    fill_cart,
)

def test_orders_keep_original_delivery_address(workflow):
    client, path = workflow
    customer_id, headers = sign_up_and_sign_in(client)

    fill_cart(client, customer_id, headers)

    first_response = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )
    assert first_response.status_code == 201
    first_order = first_response.json()
    assert first_order["delivery_address"] == "5 Home St"

    updated = client.put(
        "/customers/me",
        headers=headers,
        json={
            "name": "Sam",
            "delivery_address": "9 New St",
        },
    )
    assert updated.status_code == 200

    previous = client.get(
        f"/customers/{customer_id}/orders/{first_order['id']}",
        headers=headers,
    )
    assert previous.status_code == 200
    assert previous.json()["delivery_address"] == "5 Home St"

    fill_cart(client, customer_id, headers)
    second_response = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )
    assert second_response.status_code == 201
    assert second_response.json()["delivery_address"] == "9 New St"

    stored_orders = json.loads(
        (path / "orders.json").read_text()
    )
    assert [
        order["delivery_address"] for order in stored_orders
    ] == ["5 Home St", "9 New St"]

    with TestClient(app) as restarted:
        history = restarted.get(
            f"/customers/{customer_id}/orders",
            headers=headers,
        )
    assert history.status_code == 200
    addresses = {
        order["id"]: order["delivery_address"]
        for order in history.json()
    }
    assert addresses[first_order["id"]] == "5 Home St"
    assert addresses[second_response.json()["id"]] == "9 New St"


def test_older_orders_without_address_still_load(workflow):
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
    records[0].pop("delivery_address", None)
    orders_path.write_text(json.dumps(records))

    response = client.get(
        f"/customers/{customer_id}/orders/{placed.json()['id']}",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["delivery_address"] is None


def test_checkout_without_saved_address(workflow):
    client, _ = workflow
    customer_id, headers = sign_up_and_sign_in(client)

    updated = client.put(
        "/customers/me",
        headers=headers,
        json={"name": "Sam", "delivery_address": None},
    )
    assert updated.status_code == 200

    fill_cart(client, customer_id, headers)
    response = client.post(
        f"/customers/{customer_id}/checkout",
        headers=headers,
    )

    assert response.status_code == 201
    assert response.json()["delivery_address"] is None