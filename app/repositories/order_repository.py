"""The only code that reads and writes data/orders.json."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

from app.schemas.delivery import Delivery
from app.schemas.order import Order, OrderStatus

_orders_lock = RLock()


class OrderRepository:
    def __init__(self, data_path):
        self.data_path = Path(data_path)

    def get_all(self) -> list[Order]:
        with _orders_lock:
            if not self.data_path.exists():
                return []
            raw = json.loads(self.data_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("Order data must be a JSON list")
        return [Order(**record) for record in raw]

    def get_by_id(self, order_id: int) -> Order | None:
        return next((o for o in self.get_all() if o.id == order_id), None)

    @contextmanager
    def locked_order(self, order_id: int) -> Iterator[Order | None]:
        """Keep the order status stable while a delivery is being created."""
        with _orders_lock:
            yield self.get_by_id(order_id)

    def get_by_customer(self, customer_id: int) -> list[Order]:
        return [o for o in self.get_all() if o.customer_id == customer_id]

    def add(self, **fields) -> Order:
        """Give the order the next unique ID and save it. IDs are never reused."""
        with _orders_lock:
            orders = self.get_all()
            next_id = max((o.id for o in orders), default=0) + 1
            order = Order(id=next_id, **fields)
            orders.append(order)
            self._save_all(orders)
        return order

    def get_by_restaurant(self, restaurant_id: int) -> list[Order]:
        return [o for o in self.get_all() if o.restaurant_id == restaurant_id]

    def update_status(self, order_id: int, status: str) -> Order | None:
        """Change ONLY the status of a saved order.

        There is deliberately no general "update order" method, so items, prices
        and totals saved at checkout can never be rewritten.
        """
        with _orders_lock:
            orders = self.get_all()
            for index, order in enumerate(orders):
                if order.id == order_id:
                    orders[index] = order.model_copy(update={"status": status})
                    self._save_all(orders)
                    return orders[index]
        return None

    def save_delivery_progress(self, delivery: Delivery, status: OrderStatus) -> None:
        """Commit delivery progress and the corresponding order status in one replacement."""
        with _orders_lock:
            orders = self.get_all()
            for index, order in enumerate(orders):
                if order.id == delivery.order_id:
                    orders[index] = order.model_copy(update={
                        "status": status,
                        "delivery_progress": delivery,
                    })
                    self._save_all(orders)
                    return
            raise LookupError(f"Order {delivery.order_id} no longer exists")

    def _save_all(self, orders: list[Order]) -> None:
        with _orders_lock:
            tmp = self.data_path.with_suffix(".tmp")
            records = []
            for order in orders:
                record = order.model_dump(mode="json")
                if order.delivery_progress is not None:
                    record["delivery_progress"] = order.delivery_progress.model_dump(mode="json")
                records.append(record)
            tmp.write_text(
                json.dumps(records, indent=2),
                encoding="utf-8",
            )
            tmp.replace(self.data_path)  # atomic: the file is never half-written
