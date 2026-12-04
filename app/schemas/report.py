from pydantic import BaseModel, Field

from app.schemas.order import OrderStatus


class RestaurantRevenue(BaseModel):
    restaurant_id: int
    restaurant_name: str
    revenue: float = Field(ge=0)


class MenuItemPopularity(BaseModel):
    """How many units of one menu item were ordered, read from order snapshots."""

    menu_item_id: int
    restaurant_id: int
    name: str
    total_quantity: int = Field(ge=0)
    order_count: int = Field(ge=0)


class OrderStatusCount(BaseModel):
    status: OrderStatus
    count: int = Field(ge=0)
