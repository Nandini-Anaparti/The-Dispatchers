from fastapi import APIRouter, Depends

from app.core.permissions import require_admin
from app.core.config import get_restaurants_data_path
from app.core.order_config import get_orders_data_path
from app.repositories.restaurant_repository import RestaurantRepository
from app.repositories.order_repository import OrderRepository
from app.schemas.report import RestaurantRevenue
from app.services.report_service import RevenueReportService

router = APIRouter(
    prefix="/reports",
    tags=["reports"],
    dependencies=[Depends(require_admin)],
)

def get_report_service() -> RevenueReportService:
    return RevenueReportService(
        RestaurantRepository(get_restaurants_data_path()),
        OrderRepository(get_orders_data_path()),
    )

@router.get(
    "/revenue-by-restaurant",
    response_model=list[RestaurantRevenue],
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Admin access required"},
    },
)

def get_revenue_by_restaurant(
    service: RevenueReportService = Depends(get_report_service),
):
    """Return each restaurant's revenue from delivered and completed orders.

    Only admins can access this report. Revenue is calculated using
    saved order totals and does not modify existing order data.
    """
    return service.get_revenue_by_restaurant()