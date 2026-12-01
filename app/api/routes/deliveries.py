from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path

from app.core.delivery_config import get_deliveries_data_path
from app.core.order_config import get_orders_data_path
from app.core.permissions import require_admin
from app.repositories.delivery_repository import (
    ActiveDeliveryExistsError,
    DeliveryRepository,
)
from app.repositories.order_repository import OrderRepository
from app.schemas.delivery import Delivery, DeliveryCreate
from app.services.delivery_service import (
    DeliveryService,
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
    },
)


def get_delivery_service() -> DeliveryService:
    return DeliveryService(
        DeliveryRepository(get_deliveries_data_path()),
        OrderRepository(get_orders_data_path()),
    )


@router.post(
    "",
    response_model=Delivery,
    status_code=201,
    responses={409: {"description": "Order is ineligible or already has an active delivery"}},
)
def create_delivery(
    data: DeliveryCreate,
    service: DeliveryService = Depends(get_delivery_service),
) -> Delivery:
    """Create a pending delivery for an order that is ready for fulfillment."""
    try:
        return service.create_delivery(data)
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (OrderNotEligibleError, ActiveDeliveryExistsError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{delivery_id}", response_model=Delivery)
def get_delivery(
    delivery_id: Annotated[int, Path(gt=0, description="ID of the saved delivery")],
    service: DeliveryService = Depends(get_delivery_service),
) -> Delivery:
    """Retrieve a saved delivery by its stable identifier."""
    delivery = service.get_delivery(delivery_id)
    if delivery is None:
        raise HTTPException(status_code=404, detail="Delivery not found")
    return delivery
