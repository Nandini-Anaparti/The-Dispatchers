"""Customer Orders page: delivery details and order cancellation."""


def orders_script(client):
    response = client.get("/frontend/orders.js")

    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    return response.text


def test_orders_page_still_loads_its_script(client):
    response = client.get("/frontend/orders.html")

    assert response.status_code == 200
    assert 'src="/frontend/orders.js"' in response.text
    assert 'id="order-history-error"' in response.text


def test_orders_page_reads_the_customers_delivery_for_orders_that_can_have_one(client):
    script = orders_script(client)

    assert "/delivery`" in script
    assert 'const deliveryStatuses = ["ready", "out_for_delivery", "delivered", "completed"]' in script
    assert "deliveryStatuses.includes(order.status)" in script
    assert "Delivery: not arranged yet" in script
    assert "driver #" in script


def test_orders_page_only_offers_cancel_while_an_order_is_placed(client):
    script = orders_script(client)

    assert 'order.status === "placed"' in script
    assert "/cancel`" in script
    assert 'method: "POST"' in script
    assert "window.confirm(" in script
    assert "can no longer be cancelled" in script


def test_orders_page_sends_the_login_token_with_delivery_and_cancel_requests(client):
    script = orders_script(client)

    assert 'const headers = { Authorization: "Bearer " + token };' in script
    assert "renderOrder(order, headers)" in script
    assert "{ headers }" in script
    assert '{ method: "POST", headers }' in script


def test_orders_page_does_not_write_server_text_as_html(client):
    script = orders_script(client)

    assert "innerHTML" not in script