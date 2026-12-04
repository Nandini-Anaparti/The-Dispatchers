"""HTTP layer for ORDER-01: customers retrieve their own orders (and, for #60, their order's delivery)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path

from app.core.config import get_users_data_path
from app.core.delivery_config import get_deliveries_data_path
from app.core.order_config import get_orders_data_path
from app.core.permissions import CustomerId, require_customer_account
from app.repositories.delivery_repository import DeliveryDataError, DeliveryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.user_repository import UserRepository
from app.schemas.delivery import Delivery
from app.schemas.order import Order
from app.services.customer_rules import CustomerInactiveError, CustomerNotFoundError
from app.services.delivery_service import DeliveryNotFoundError, DeliveryService
from app.services.order_service import (
    OrderNotCancellableError, OrderNotFoundError, OrderService,
)

OrderId = Annotated[int, Path(description="ID of a saved order belonging to this customer")]

router = APIRouter(
    prefix="/customers/{customer_id}/orders",
    tags=["orders"],
    dependencies=[Depends(require_customer_account)],
)

ERRORS = {
    CustomerNotFoundError: (404, "Customer not found"),
    CustomerInactiveError: (403, "Customer account is deactivated"),
    OrderNotFoundError: (404, "Order not found"),
    OrderNotCancellableError: (409, "This order can no longer be cancelled"),
    DeliveryNotFoundError: (404, "This order does not have a delivery yet"),
    DeliveryDataError: (503, "Delivery storage unavailable"),
}

RESPONSES = {
    401: {"description": "Missing or invalid authentication"},
    403: {"description": "Access requires the signed-in customer's own account"},
    404: {"description": "Customer or order not found, including orders belonging to another customer"},
}


def get_order_service() -> OrderService:
    return OrderService(
        OrderRepository(get_orders_data_path()),
        user_repo=UserRepository(get_users_data_path()),
    )


def get_delivery_service() -> DeliveryService:
    return DeliveryService(
        DeliveryRepository(get_deliveries_data_path()),
        OrderRepository(get_orders_data_path()),
    )


def call(action):
    try:
        return action()
    except tuple(ERRORS) as exc:
        status, detail = ERRORS[type(exc)]
        raise HTTPException(status_code=status, detail=detail) from exc


@router.get("", response_model=list[Order], responses=RESPONSES,
            summary="Your order history (newest first)")
def list_orders(customer_id: CustomerId, service: OrderService = Depends(get_order_service)):
    """Return the customer's saved orders newest first, or an empty list if they have no orders."""
    return call(lambda: service.list_orders(customer_id))


@router.get("/{order_id}", response_model=Order, responses=RESPONSES,
            summary="One of your orders")
def get_order(customer_id: CustomerId, order_id: OrderId, service: OrderService = Depends(get_order_service)):
    """Return a saved order with its checkout-time prices. A missing order or one owned by another customer returns 404."""
    return call(lambda: service.get_order(customer_id, order_id))


@router.post("/{order_id}/cancel", response_model=Order,
             responses={**RESPONSES, 409: {"description": "Order is past the point where it can be cancelled"}},
             summary="Cancel one of your orders (only while it is still placed)")
def cancel_order(customer_id: CustomerId, order_id: OrderId, service: OrderService = Depends(get_order_service)):
    """Cancel the customer's own placed order and keep it in order history.

    A missing order or one belonging to another customer returns 404.
    An owned order in any state other than placed returns 409.
    """
    return call(lambda: service.cancel_order(customer_id, order_id))


@router.get("/{order_id}/delivery", response_model=Delivery,
            responses={**RESPONSES, 503: {"description": "Delivery storage unavailable"}},
            summary="Delivery information for one of your orders")
def get_order_delivery(customer_id: CustomerId, order_id: OrderId,
                       service: OrderService = Depends(get_order_service),
                       deliveries: DeliveryService = Depends(get_delivery_service)):
    """Return the delivery ID, order ID, delivery status and driver ID for the customer's own order.

    The ownership check is the same as for the order itself, so another customer's order
    returns 404. An owned order that has no delivery yet also returns 404.
    """
    order = call(lambda: service.get_order(customer_id, order_id))
    return call(lambda: deliveries.get_delivery_for_order(order.id))
