from app.schemas.order import ALLOWED_TRANSITIONS, OrderStatus


class InvalidStatusTransitionError(Exception):
    pass


DELIVERY_CONTROLLED_STATUSES = {"out_for_delivery", "delivered"}
def order_is_ready_for_delivery(status: OrderStatus) -> bool:
    return status == "ready"


def require_order_transition(
    current: OrderStatus, target: OrderStatus, *, delivery_transition: bool = False,
) -> None:
    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidStatusTransitionError(f"Cannot change status from {current} to {target}")

    if target in DELIVERY_CONTROLLED_STATUSES and not delivery_transition:
        raise InvalidStatusTransitionError("This order status is controlled by delivery progress")
