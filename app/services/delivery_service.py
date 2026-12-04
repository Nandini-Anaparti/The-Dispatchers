"""Business rules for delivery creation and status management."""

from collections.abc import Iterator
from contextlib import contextmanager

from app.schemas.delivery import Delivery, DeliveryCreate
from app.schemas.order import Order
from app.services.order_lifecycle import (
    InvalidStatusTransitionError,
    order_is_ready_for_delivery,
    require_order_transition,
)


class OrderNotFoundError(Exception):
    pass


class OrderNotEligibleError(Exception):
    pass


class DeliveryNotFoundError(Exception):
    pass


class InvalidDeliveryTransitionError(Exception):
    pass

# Every allowed delivery change, and the order status the order moves to with it.
# A change that is not listed here is rejected, so there is one place to read the rules.
DELIVERY_TRANSITIONS = {
    ("pending", "out_for_delivery"): "out_for_delivery",
    ("out_for_delivery", "completed"): "delivered",
}

class DeliveryService:
    def __init__(self, delivery_repository, order_repository):
        self.delivery_repository = delivery_repository
        self.order_repository = order_repository

    def create_delivery(self, data: DeliveryCreate) -> Delivery:
        with self.order_repository.locked_order(data.order_id) as order:
            if order is None:
                raise OrderNotFoundError(
                    f"Order {data.order_id} not found"
                )

            if not order_is_ready_for_delivery(order.status):
                raise OrderNotEligibleError(
                    f"Order {data.order_id} is not ready for delivery"
                )

            return self.delivery_repository.add_pending(data.order_id)

    def get_delivery(self, delivery_id: int) -> Delivery:
        """Return a delivery with its current progress, or raise DeliveryNotFoundError.

        Uses the same lookup as assign, dispatch and complete, so a missing delivery
        is reported the same way by every delivery operation.
        """
        registered = self._require_registered_delivery(delivery_id)
        order = self.order_repository.get_by_id(registered.order_id)
        return self._current_delivery(registered, order)

    def get_delivery_for_order(self, order_id: int) -> Delivery:
        """Return the delivery for an order (used by the customer's own-order view)."""
        deliveries = self.delivery_repository.get_by_order(order_id)
        if not deliveries:
            raise DeliveryNotFoundError(f"Order {order_id} has no delivery yet")

        latest = max(deliveries, key=lambda delivery: delivery.id)
        order = self.order_repository.get_by_id(order_id)
        return self._current_delivery(latest, order)


    def assign_driver(self, delivery_id: int, driver_id: int) -> Delivery:
        """Give a pending delivery a driver (agreed representation: a positive integer driver ID).

        A pending delivery can be reassigned to another driver. Once the delivery is out
        for delivery or completed, the driver can no longer change.
        """
        with self._locked_delivery(delivery_id) as (delivery, order):
            if (
                delivery.status != "pending"
                or not order_is_ready_for_delivery(order.status)
            ):
                raise InvalidDeliveryTransitionError(
                    "A driver can only be assigned before dispatch"
                )

            updated = delivery.model_copy(
                update={"driver_id": driver_id}
            )

            self.order_repository.save_delivery_progress(
                updated,
                order.status,
            )

            return updated

    def update_status(self, delivery_id: int, status: str) -> Delivery:
        with self._locked_delivery(delivery_id) as (delivery, order):
            if delivery.status == "completed":
                raise InvalidDeliveryTransitionError(
                    "Delivery is already completed"
                )
            order_status = DELIVERY_TRANSITIONS.get((delivery.status, status))

            if order_status is None:
                raise InvalidDeliveryTransitionError(
                    f"Cannot change delivery status from {delivery.status} to {status}"
                )

            if status == "out_for_delivery" and delivery.driver_id is None:
                raise InvalidDeliveryTransitionError(
                    "Assign a driver before dispatch"
                )

            try:
                require_order_transition(
                    order.status,
                    order_status,
                    delivery_transition=True,
                )
            except InvalidStatusTransitionError as exc:
                raise InvalidDeliveryTransitionError(str(exc)) from exc

            updated = delivery.model_copy(
                update={"status": status}
            )

            self.order_repository.save_delivery_progress(
                updated,
                order_status,
            )

            return updated

    @contextmanager
    def _locked_delivery(self, delivery_id: int) -> Iterator[tuple[Delivery, Order]]:
        """Find a delivery and lock its order, so both are read and changed together.

        Shared by every delivery change (assign, dispatch, complete) so the
        lookup and the "order missing" rule live in one place.
        """
        registered = self._require_registered_delivery(delivery_id)

        with self.order_repository.locked_order(registered.order_id) as order:
            if order is None:
                raise DeliveryNotFoundError(
                    f"Order {registered.order_id} not found"
                )

            yield self._current_delivery(registered, order), order

    def _require_registered_delivery(self, delivery_id: int) -> Delivery:
        delivery = self.delivery_repository.get_by_id(delivery_id)

        if delivery is None:
            raise DeliveryNotFoundError(
                f"Delivery {delivery_id} not found"
            )

        return delivery

    @staticmethod
    def _current_delivery(
        registered: Delivery,
        order: Order | None,
    ) -> Delivery:
        # Delivery creation is stored separately.
        # Later progress is saved with the order.
        if order is not None and order.delivery_progress is not None:
            if order.delivery_progress.id == registered.id:
                return order.delivery_progress

        return registered
    