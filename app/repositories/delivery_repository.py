"""Load and save delivery records using JSON."""

import json
from pathlib import Path
from threading import RLock

from app.schemas.delivery import Delivery

_deliveries_lock = RLock()


class ActiveDeliveryExistsError(Exception):
    pass


class DeliveryDataError(Exception):
    """deliveries.json exists but is not a valid list of deliveries."""


class DeliveryRepository:
    def __init__(self, data_path):
        self.data_path = Path(data_path)

    def get_all(self) -> list[Delivery]:
        try:
            with self.data_path.open("r", encoding="utf-8") as file:
                records = json.load(file)
        except FileNotFoundError:
            return []
        except json.JSONDecodeError as exc:
            raise DeliveryDataError(f"{self.data_path.name} is not valid JSON") from exc

        # A damaged file must give a clear storage error, not crash the request.
        if not isinstance(records, list):
            raise DeliveryDataError(f"{self.data_path.name} must contain a JSON list")
        try:
            return [Delivery(**record) for record in records]
        except (TypeError, ValueError) as exc:
            raise DeliveryDataError(f"{self.data_path.name} has an invalid delivery record") from exc

    def get_by_id(self, delivery_id: int) -> Delivery | None:
        for delivery in self.get_all():
            if delivery.id == delivery_id:
                return delivery

        return None

    def get_by_order(self, order_id: int) -> list[Delivery]:
        return [
            delivery
            for delivery in self.get_all()
            if delivery.order_id == order_id
        ]

    def add_pending(self, order_id: int) -> Delivery:
        with _deliveries_lock:
            deliveries = self.get_all()
            if any(delivery.order_id == order_id and delivery.status == "pending"
                   for delivery in deliveries):
                raise ActiveDeliveryExistsError(
                    f"Order {order_id} already has an active delivery"
                )

            next_id = max((delivery.id for delivery in deliveries), default=0) + 1
            delivery = Delivery(id=next_id, order_id=order_id)
            deliveries.append(delivery)
            self._save_all(deliveries)
            return delivery

    def _save_all(self, deliveries: list[Delivery]) -> None:
        temporary_path = self.data_path.with_suffix(
            self.data_path.suffix + ".tmp"
        )

        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(
                [delivery.model_dump() for delivery in deliveries],
                file,
                indent=2,
            )

        temporary_path.replace(self.data_path)