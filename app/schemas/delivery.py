from typing import Literal

from pydantic import BaseModel, Field


DeliveryStatus = Literal["pending", "out_for_delivery", "completed"]


class DriverAssignment(BaseModel):
    """Team-agreed driver representation: a positive whole-number driver ID.

    strict=True rejects strings ("42"), decimals (1.5) and booleans, so only a
    real integer ID is accepted. Anything else returns 422 and saves nothing.
    """

    driver_id: int = Field(gt=0, strict=True)


class DeliveryStatusUpdate(BaseModel):
    status: Literal["out_for_delivery", "completed"]


class DeliveryCreate(BaseModel):
    """Information supplied when requesting a delivery."""

    order_id: int = Field(gt=0)


class Delivery(BaseModel):
    """A delivery record created by the backend."""

    id: int = Field(gt=0)
    order_id: int = Field(gt=0)
    status: DeliveryStatus = "pending"
    driver_id: int | None = Field(default=None, gt=0)
    