from decimal import Decimal, ROUND_HALF_UP

from app.schemas.report import RestaurantRevenue

QUALIFYING_STATUSES = {"delivered", "completed"}

class RevenueReportService:
    def __init__(self, restaurant_repo, order_repo):
        self.restaurant_repo = restaurant_repo
        self.order_repo = order_repo

    def get_revenue_by_restaurant(self) -> list[RestaurantRevenue]:
        restaurants = self.restaurant_repo.get_all()
        orders = self.order_repo.get_all()

        revenue = {
            restaurant.id: Decimal("0.00")
            for restaurant in restaurants
        }
        counted_orders = set()

        for order in orders:
            if order.status not in QUALIFYING_STATUSES:
                continue

            if order.id in counted_orders:
                continue

            if order.restaurant_id not in revenue:
                continue

            counted_orders.add(order.id)

            # Use the total saved when the order was placed.
            revenue[order.restaurant_id] += Decimal(str(order.total))

        results = []

        for restaurant in sorted(restaurants, key=lambda r: r.id):
            amount = revenue[restaurant.id].quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )

            results.append(
                RestaurantRevenue(
                    restaurant_id=restaurant.id,
                    restaurant_name=restaurant.name,
                    revenue=float(amount),
                )
            )

        return results