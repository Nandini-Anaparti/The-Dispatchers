
"""Order business rules.

CHECKOUT-03: create_order() turns a validated, re-priced cart into a saved order snapshot.
It is called AFTER checkout validation (CHECKOUT-01) and price recalculation (CHECKOUT-02),
which produce a CartView with current prices and the backend total.

CHECKOUT-04: finalize_checkout() saves the order FIRST and only then closes the cart.
If saving the order fails, the cart is left exactly as it was.

ORDER-01: get_order() and list_orders() let a customer see their own orders.

ORDER-02: update_status() moves an order through its lifecycle using
ALLOWED_TRANSITIONS; anything else is rejected.

ORDER-03: cancel_order() lets a customer cancel their own order while it is
still "placed" (before the restaurant starts preparing it).

ORDER-04: orders are never deleted and only their status can change
(OrderRepository.update_status), so completed and cancelled orders keep the
items and checkout-time prices they were saved with.
"""

from datetime import datetime, timezone

from app.core.config import get_users_data_path
from app.repositories.user_repository import UserRepository
from app.schemas.cart import Cart, CartView
from app.schemas.order import Order, OrderItem, OrderStatus
from app.services.customer_rules import require_active_customer
from app.services.order_lifecycle import (
    InvalidStatusTransitionError as InvalidStatusTransitionError,
    require_order_transition,
)


class EmptyOrderError(Exception): pass
class CartMismatchError(Exception): pass
class OrderNotFoundError(Exception): pass
class OrderNotCancellableError(Exception): pass
class CheckoutPersistenceError(Exception): pass


# Team-agreed rule: a customer may cancel only before preparation starts.
CUSTOMER_CANCELLABLE_STATUSES = {"placed"}


class OrderService:
    def __init__(self, order_repo, cart_repo=None, now=None, *, user_repo=None):
        self.order_repo = order_repo
        self.cart_repo = cart_repo
        self.user_repo = user_repo
        self.now = now or (lambda: datetime.now(timezone.utc))

    def create_order(
        self,
        priced_cart: CartView,
        delivery_address: str | None = None,
        *,
        cart_id: int | None = None,
    ) -> Order:
        if not priced_cart.items or priced_cart.restaurant_id is None:
            raise EmptyOrderError()

        items = [
            OrderItem(
                menu_item_id=line.menu_item_id,
                name=line.name,
                unit_price=line.unit_price,
                quantity=line.quantity,
                line_total=line.line_total,
            )
            for line in priced_cart.items
        ]

        return self.order_repo.add(
            customer_id=priced_cart.customer_id,
            restaurant_id=priced_cart.restaurant_id,
            cart_id=cart_id,
            items=items,
            subtotal=priced_cart.subtotal,
            delivery_fee=priced_cart.delivery_fee,
            total=priced_cart.total,
            status="placed",
            created_at=self.now(),
            delivery_address=delivery_address,
        )

    def finalize_checkout(self, cart: Cart, priced_cart: CartView) -> Order:
        if cart.id != priced_cart.id or cart.customer_id != priced_cart.customer_id:
            raise CartMismatchError()

        user_repo = (
            self.user_repo
            if self.user_repo is not None
            else UserRepository(get_users_data_path())
        )

        customer = require_active_customer(user_repo, cart.customer_id)

        # Save the order first, including the original cart ID
        # and the customer's delivery address at checkout.
        order = self.create_order(
            priced_cart,
            delivery_address=customer.delivery_address,
            cart_id=cart.id,
        )

        # Only close the cart after the order has been saved.
        self.close_checkout_cart(cart)
        return order

    def list_orders(self, customer_id: int) -> list[Order]:
        require_active_customer(self.user_repo, customer_id)
        orders = self.order_repo.get_by_customer(customer_id)
        return sorted(
            orders,
            key=lambda o: (o.created_at, o.id),
            reverse=True,
        )

    def get_order(self, customer_id: int, order_id: int) -> Order:
        require_active_customer(self.user_repo, customer_id)
        order = self.order_repo.get_by_id(order_id)

        # Another customer's order looks "not found",
        # so IDs can't be probed.
        if order is None or order.customer_id != customer_id:
            raise OrderNotFoundError()

        return order

    def list_restaurant_orders(self, restaurant_id: int) -> list[Order]:
        orders = self.order_repo.get_by_restaurant(restaurant_id)
        return sorted(
            orders,
            key=lambda o: (o.created_at, o.id),
            reverse=True,
        )

    def update_status(self, restaurant_id: int, order_id: int, new_status: OrderStatus) -> Order:
        with self.order_repo.locked_order(order_id) as order:
            # Staff of another restaurant get "not found", not someone else's order.
            if order is None or order.restaurant_id != restaurant_id:
                raise OrderNotFoundError()
            require_order_transition(order.status, new_status)
            return self.order_repo.update_status(order_id, new_status)

    def cancel_order(self, customer_id: int, order_id: int) -> Order:
        order = self.get_order(customer_id, order_id)  # checks customer + ownership
        with self.order_repo.locked_order(order.id) as current:
            if current.status not in CUSTOMER_CANCELLABLE_STATUSES:
                raise OrderNotCancellableError(f"Orders that are {current.status} cannot be cancelled")
            require_order_transition(current.status, "cancelled")
            return self.order_repo.update_status(order_id, "cancelled")

    def close_checkout_cart(self, cart: Cart) -> None:
        closed = cart.model_copy(update={"status": "checked_out"})

        try:
            updated = self.cart_repo.update(closed)
        except OSError as exc:
            raise CheckoutPersistenceError(
                "The order was saved, but the cart could not be updated"
            ) from exc

        if updated is None:
            raise CheckoutPersistenceError(
                "The order was saved, but the cart could not be updated"
            )

    def recover_existing_order(self, cart: Cart) -> Order | None:
        existing = self.order_repo.get_by_cart_id(cart.id)

        if existing is None:
            return None

        if existing.customer_id != cart.customer_id:
            raise CartMismatchError()

        self.close_checkout_cart(cart)
        return existing
