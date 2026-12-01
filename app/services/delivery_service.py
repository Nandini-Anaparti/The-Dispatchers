"""Business rules for delivery creation."""

from app.schemas.delivery import Delivery, DeliveryCreate


class OrderNotFoundError(Exception):
    pass


class OrderNotEligibleError(Exception):
    pass


class DeliveryService:
    def __init__(self, delivery_repository, order_repository):
        self.delivery_repository = delivery_repository
        self.order_repository = order_repository

    def create_delivery(self, data: DeliveryCreate) -> Delivery:
        with self.order_repository.locked_order(data.order_id) as order:
            if order is None:
                raise OrderNotFoundError(f"Order {data.order_id} not found")

            if order.status != "ready":
                raise OrderNotEligibleError(
                    f"Order {data.order_id} is not ready for delivery"
                )

            return self.delivery_repository.add_pending(data.order_id)

    def get_delivery(self, delivery_id: int) -> Delivery | None:
        return self.delivery_repository.get_by_id(delivery_id)
