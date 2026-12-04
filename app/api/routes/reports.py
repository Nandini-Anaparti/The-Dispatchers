from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.permissions import require_admin
from app.core.config import get_restaurants_data_path
from app.core.order_config import get_orders_data_path
from app.repositories.restaurant_repository import RestaurantRepository
from app.repositories.order_repository import OrderRepository
from app.schemas.report import MenuItemPopularity, OrderStatusCount, RestaurantRevenue
from app.services.report_service import ReportService

router = APIRouter(
    prefix="/reports",
    tags=["reports"],
    dependencies=[Depends(require_admin)],
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
        503: {"description": "Order data unavailable"},
    },
)


def get_report_service() -> ReportService:
    return ReportService(
        RestaurantRepository(get_restaurants_data_path()),
        OrderRepository(get_orders_data_path()),
    )


def _run(report):
    """Turn a storage failure into a clear 503 instead of a 500."""
    try:
        return report()
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Order data unavailable") from exc


@router.get("/revenue-by-restaurant", response_model=list[RestaurantRevenue])
def get_revenue_by_restaurant(service: ReportService = Depends(get_report_service)):
    """Return each restaurant's revenue from delivered and completed orders.

    Only admins can access this report. Revenue is calculated using
    saved order totals and does not modify existing order data.
    """
    return _run(service.get_revenue_by_restaurant)


@router.get("/most-ordered-items", response_model=list[MenuItemPopularity])
def get_most_ordered_items(
    limit: Annotated[int, Query(ge=1, le=100, description="Maximum items to return")] = 10,
    service: ReportService = Depends(get_report_service),
):
    """Rank menu items by total quantity ordered across all non-cancelled orders.

    Uses the item snapshot saved on each order. Ties are broken by number of
    orders, then by lower menu_item_id.
    """
    return _run(lambda: service.get_most_ordered_items(limit))


@router.get("/order-counts-by-status", response_model=list[OrderStatusCount])
def get_order_counts_by_status(service: ReportService = Depends(get_report_service)):
    """Count saved orders in every status, including completed and cancelled.

    Every status is always listed, with 0 when no order has it.
    """
    return _run(service.get_order_counts_by_status)
