"""
What the audit log records of the shop. The variants of an item show on the
page of the item, the lines of an order on the page of the order.
"""

import audit


def register() -> None:
    """Register the models of the shop with the audit log."""
    from shop.models import Category
    from shop.models import CollectionPoint
    from shop.models import Delivery
    from shop.models import DeliveryLine
    from shop.models import Invoice
    from shop.models import Item
    from shop.models import Order
    from shop.models import OrderLine
    from shop.models import StockCorrection
    from shop.models import Variant
    from shop.models import VatRate

    audit.register(Category)
    audit.register(VatRate)
    audit.register(Item)
    audit.register(Variant, related="item")
    audit.register(Delivery)
    audit.register(DeliveryLine, related="delivery")
    audit.register(StockCorrection)
    audit.register(Order)
    audit.register(OrderLine, related="order")
    audit.register(Invoice, related="order")
    audit.register(CollectionPoint, related="event")
