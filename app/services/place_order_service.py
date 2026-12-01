from threading import RLock

from app.schemas.order import Order
from app.services.checkout_service import ActiveCartNotFoundError
from app.services.customer_rules import require_active_customer

_checkout_lock = RLock()

class PlaceOrderService:
    def __init__(self, checkout_service, order_service):
        self.checkout_service = checkout_service
        self.order_service = order_service

    def place_order(self, customer_id: int) -> Order:
        with _checkout_lock:
            require_active_customer(
                self.checkout_service.user_repo,
                customer_id,
            )

            cart = self.checkout_service.cart_repo.get_active_by_customer(
                customer_id
            )

            if cart is None:
                raise ActiveCartNotFoundError()

            existing = self.order_service.recover_existing_order(cart)

            if existing is not None:
                return existing

            validated = self.checkout_service.validate(customer_id)
            priced_cart = self.checkout_service.price(validated)

            return self.order_service.finalize_checkout(
                validated.cart,
                priced_cart,
            )