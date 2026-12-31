"""
The stock of each size. It changes only by booking a delivery or a correction,
so that every change has a record.
"""

from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

import audit
from shop.models import Delivery
from shop.models import DeliveryLine
from shop.models import StockCorrection
from shop.models import Variant


def _lock(ids: Iterable[int]) -> dict[int, Variant]:
    """Load the variants and keep others from changing them until committed.

    Args:
        ids: The ids of the variants.

    Returns:
        The variants by id.
    """
    variants = Variant.objects.select_for_update(of=("self",)).select_related("item")
    return variants.in_bulk(ids)


@transaction.atomic
def book_delivery(lines: list[dict], **fields: Any) -> Delivery:
    """Record a delivery and add its goods to the stock.

    What arrives is no longer expected. It takes the same number of queries
    however many lines there are.

    Args:
        lines: The variant and quantity of each line.
        **fields: The values of the delivery.

    Returns:
        The delivery.
    """
    delivery = Delivery.objects.create(**fields)
    variants = _lock([line["variant"].pk for line in lines])
    new = []
    for line in lines:
        variant = variants[line["variant"].pk]
        variant.on_hand += line["quantity"]
        variant.expected_on = None
        new.append(
            DeliveryLine(delivery=delivery, variant=variant, quantity=line["quantity"])
        )
    audit.bulk_create(DeliveryLine, new)
    audit.bulk_save(variants.values(), ["on_hand", "expected_on"])
    return delivery


@transaction.atomic
def book_correction(variant: Variant, quantity: int, **fields: Any) -> StockCorrection:
    """Record a correction and apply it to the stock.

    Args:
        variant: The variant.
        quantity: What to add, or to take away if negative.
        **fields: The other values of the correction.

    Returns:
        The correction.

    Raises:
        ValidationError: If more would be taken away than there is.
    """
    variant = _lock([variant.pk])[variant.pk]
    if variant.on_hand + quantity < 0:
        raise ValidationError({"quantity": [_("There is not that much in stock.")]})
    variant.on_hand += quantity
    variant.save(update_fields=["on_hand"])
    return StockCorrection.objects.create(variant=variant, quantity=quantity, **fields)
