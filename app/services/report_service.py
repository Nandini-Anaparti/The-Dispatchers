"""Read-only reports calculated from persisted orders.

Every report reads the order snapshots saved at checkout, never the current
menu, so later price changes, renames or deactivations do not change a report.
No report ever writes to persistence.

Shared rules (documented in docs/milestone3/REPORTING_RULES.md):
- An order ID is counted at most once, even if the file contains a duplicate record.
- Revenue counts delivered and completed orders only.
- Most-ordered items count every order except cancelled ones.
- Order counts include every status, including completed and cancelled.
"""

from decimal import Decimal, ROUND_HALF_UP
from typing import get_args

from app.schemas.order import Order, OrderStatus
from app.schemas.report import MenuItemPopularity, OrderStatusCount, RestaurantRevenue

REVENUE_STATUSES = {"delivered", "completed"}
# Kept for anything that imported the old name.
QUALIFYING_STATUSES = REVENUE_STATUSES

# Lifecycle order, so the status report always reads top to bottom.
ORDER_STATUSES: tuple[str, ...] = get_args(OrderStatus)


class ReportService:
    def __init__(self, restaurant_repo, order_repo):
        self.restaurant_repo = restaurant_repo
        self.order_repo = order_repo

    def _unique_orders(self) -> list[Order]:
        """Every saved order once, so a duplicated record can never inflate a report."""
        seen: set[int] = set()
        unique = []
        for order in self.order_repo.get_all():
            if order.id in seen:
                continue
            seen.add(order.id)
            unique.append(order)
        return unique

    def get_revenue_by_restaurant(self) -> list[RestaurantRevenue]:
        restaurants = self.restaurant_repo.get_all()
        revenue = {restaurant.id: Decimal("0.00") for restaurant in restaurants}

        for order in self._unique_orders():
            if order.status not in REVENUE_STATUSES:
                continue
            if order.restaurant_id not in revenue:
                continue
            # Use the total saved when the order was placed.
            revenue[order.restaurant_id] += Decimal(str(order.total))

        return [
            RestaurantRevenue(
                restaurant_id=restaurant.id,
                restaurant_name=restaurant.name,
                revenue=float(
                    revenue[restaurant.id].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                ),
            )
            for restaurant in sorted(restaurants, key=lambda r: r.id)
        ]

    def get_most_ordered_items(self, limit: int | None = None) -> list[MenuItemPopularity]:
        """Rank menu items by total quantity ordered.

        Ties: higher total_quantity first, then more separate orders, then the
        lower menu_item_id. This makes the order fully deterministic.
        The name shown is the one saved on the most recent order containing the item.
        """
        totals: dict[tuple[int, int], dict] = {}

        orders = sorted(self._unique_orders(), key=lambda o: (o.created_at, o.id))
        for order in orders:
            if order.status == "cancelled":
                continue
            counted_in_this_order: set[int] = set()
            for item in order.items:
                entry = totals.setdefault((order.restaurant_id, item.menu_item_id), {
                    "menu_item_id": item.menu_item_id,
                    "restaurant_id": order.restaurant_id,
                    "name": item.name,
                    "total_quantity": 0,
                    "order_count": 0,
                })
                entry["total_quantity"] += item.quantity
                # An item listed on two lines of one order still counts as one order.
                if item.menu_item_id not in counted_in_this_order:
                    entry["order_count"] += 1
                    counted_in_this_order.add(item.menu_item_id)
                entry["name"] = item.name  # latest snapshot name wins

        ranked = sorted(
            totals.values(),
            key=lambda e: (
                -e["total_quantity"], -e["order_count"], e["menu_item_id"], e["restaurant_id"],
            ),
        )
        if limit is not None:
            ranked = ranked[:limit]
        return [MenuItemPopularity(**entry) for entry in ranked]

    def get_order_counts_by_status(self) -> list[OrderStatusCount]:
        """Count orders in every status; statuses with no orders return 0."""
        counts = {status: 0 for status in ORDER_STATUSES}
        for order in self._unique_orders():
            counts[order.status] += 1
        return [OrderStatusCount(status=status, count=counts[status]) for status in ORDER_STATUSES]


# The revenue report was first written as its own class; keep the name working.
RevenueReportService = ReportService
