from pydantic import BaseModel, Field

class RestaurantRevenue(BaseModel):
    restaurant_id: int
    restaurant_name: str
    revenue: float = Field(ge=0)