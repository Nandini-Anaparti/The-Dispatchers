from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path

from app.core.delivery_config import get_deliveries_data_path
from app.core.order_config import get_orders_data_path
from app.core.permissions import require_admin
from app.repositories.delivery_repository import (
    ActiveDeliveryExistsError,
    DeliveryDataError,
    DeliveryRepository,
)
from app.repositories.order_repository import OrderRepository
from app.schemas.delivery import (
    Delivery,
    DeliveryCreate,
    DeliveryStatusUpdate,
    DriverAssignment,
)
from app.services.delivery_service import (
    DeliveryNotFoundError,
    DeliveryService,
    InvalidDeliveryTransitionError,
    OrderNotEligibleError,
    OrderNotFoundError,
)

router = APIRouter(
    prefix="/deliveries",
    tags=["deliveries"],
    dependencies=[Depends(require_admin)],
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        404: {"description": "Order or delivery not found"},
        503: {"description": "Delivery storage unavailable"},
    },
)

DeliveryId = Annotated[
    int,
    Path(gt=0, description="ID of the saved delivery"),
]

TRANSITION_ERRORS = {
    409: {"description": "Delivery cannot make the requested change"}
}

# One place that turns delivery errors into HTTP responses (same idea as ERRORS
# in orders.py), instead of repeating the same try/except in every endpoint.
NOT_FOUND = (OrderNotFoundError, DeliveryNotFoundError)
CONFLICT = (OrderNotEligibleError, ActiveDeliveryExistsError, InvalidDeliveryTransitionError)
STORAGE_UNAVAILABLE = (OSError, DeliveryDataError)


def call(action):
    try:
        return action()
    except NOT_FOUND as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CONFLICT as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except STORAGE_UNAVAILABLE as exc:
        raise HTTPException(status_code=503, detail="Delivery storage unavailable") from exc


def get_delivery_service() -> DeliveryService:
    return DeliveryService(
        DeliveryRepository(get_deliveries_data_path()),
        OrderRepository(get_orders_data_path()),
    )


@router.post(
    "",
    response_model=Delivery,
    status_code=201,
    responses={
        409: {
            "description": "Order is ineligible or already has an active delivery"
        }
    },
)
def create_delivery(
    data: DeliveryCreate,
    service: DeliveryService = Depends(get_delivery_service),
) -> Delivery:
    """Create a pending delivery for an order that is ready for fulfillment."""
    return call(lambda: service.create_delivery(data))


@router.get("/order/{order_id}", response_model=Delivery)
def get_delivery_for_order(
    order_id: Annotated[int, Path(gt=0, description="ID of the order")],
    service: DeliveryService = Depends(get_delivery_service),
) -> Delivery:
    """Retrieve the current delivery for an order (used by the admin orders page)."""
    return call(lambda: service.get_delivery_for_order(order_id))


@router.get("/{delivery_id}", response_model=Delivery)
def get_delivery(
    delivery_id: DeliveryId,
    service: DeliveryService = Depends(get_delivery_service),
) -> Delivery:
    """Retrieve a saved delivery by its stable identifier: its ID, order ID, status and driver ID."""
    
    return call(lambda: service.get_delivery(delivery_id))


@router.put(
    "/{delivery_id}/driver",
    response_model=Delivery,
    responses=TRANSITION_ERRORS,
)
def assign_driver(
    delivery_id: DeliveryId,
    data: DriverAssignment,
    service: DeliveryService = Depends(get_delivery_service),
) -> Delivery:
    """Assign a driver to a pending delivery before it goes out for delivery."""
    return call(lambda: service.assign_driver(delivery_id, data.driver_id))


@router.patch(
    "/{delivery_id}/status",
    response_model=Delivery,
    responses=TRANSITION_ERRORS,
)
def update_delivery_status(
    delivery_id: DeliveryId,
    data: DeliveryStatusUpdate,
    service: DeliveryService = Depends(get_delivery_service),
) -> Delivery:
    """Dispatch an assigned delivery or complete it and deliver the associated order."""
    return call(lambda: service.update_status(delivery_id, data.status))
