"""
What the audit log records of the shop's catalogue. The variants of an item
show on the page of the item.
"""

import audit


def register() -> None:
    """Register the models of the shop with the audit log."""
    from shop.models import Category
    from shop.models import Delivery
    from shop.models import DeliveryLine
    from shop.models import Item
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
