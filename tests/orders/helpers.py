"""Small helpers shared by the order lifecycle tests."""

from datetime import datetime, timedelta, timezone

from app.core.auth import create_access_token
from app.repositories.delivery_repository import DeliveryRepository
from app.schemas.delivery import DeliveryCreate
from app.services.delivery_service import DeliveryService
from app.services.order_service import OrderService


def auth(user_id):
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def place_orders(order_env, priced_cart, customer_id=1, count=1):
    """Create orders through CHECKOUT-03 with a clock that moves 1 minute each time."""
    ticks = iter(datetime(2026, 11, 18, tzinfo=timezone.utc) + timedelta(minutes=i) for i in range(20))
    service = OrderService(order_env.order_repo, now=lambda: next(ticks))
    cart = priced_cart.model_copy(update={"customer_id": customer_id})
    return [service.create_order(cart) for _ in range(count)]


def move_to(service, order, *statuses):
    """Walk an order through several statuses using the real transition rules."""
    for status in statuses:
        if status == "delivered":
            delivery_service = DeliveryService(
                DeliveryRepository(service.order_repo.data_path.with_name("deliveries.json")),
                service.order_repo,
            )
            delivery = delivery_service.create_delivery(DeliveryCreate(order_id=order.id))
            delivery_service.assign_driver(delivery.id, 1)
            delivery_service.update_status(delivery.id, "out_for_delivery")
            delivery_service.update_status(delivery.id, "completed")
            order = service.order_repo.get_by_id(order.id)
        else:
            order = service.update_status(order.restaurant_id, order.id, status)
    return order
