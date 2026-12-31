"""
The stock of each size. It changes only by booking a delivery or a correction,
so that every change has a record. Pieces in stock are reserved for the open
orders, oldest first.

Whoever changes stock or orders locks the variants concerned first (lock), so
that no piece is promised twice.
"""

from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

import audit
from shop.models import Delivery
from shop.models import DeliveryLine
from shop.models import Order
from shop.models import OrderLine
from shop.models import StockCorrection
from shop.models import Variant


def lock(ids: Iterable[int]) -> dict[int, Variant]:
    """Load the variants and keep others from changing them until committed.

    Args:
        ids: The ids of the variants.

    Returns:
        The variants by id.
    """
    variants = Variant.objects.select_for_update(of=("self",)).select_related(
        "item", "item__vat_rate"
    )
    return variants.in_bulk(ids)


def allocate(variants: dict[int, Variant]) -> None:
    """Share the stock of the variants among the open orders and save them.

    Free pieces go to the oldest order that waits for them. Should there be
    less in stock than is reserved, the newest orders lose theirs. It takes
    the same number of queries however many variants and orders there are.

    Args:
        variants: Locked variants by id, with their new stock.
    """
    lines = OrderLine.objects.filter(
        variant__in=variants, order__status__in=Order.OPEN
    ).order_by("order_id", "pk")
    by_variant = {pk: [] for pk in variants}
    for line in lines.select_related("order"):
        by_variant[line.variant_id].append(line)
    changed = []
    for pk, variant in variants.items():
        if variant.item.made_to_order:
            continue
        held = by_variant[pk]
        free = variant.on_hand - sum(line.reserved for line in held)
        for line in held if free > 0 else reversed(held):
            wanted = line.remaining - line.reserved
            move = min(free, wanted) if free > 0 else max(free, -line.reserved)
            if move:
                line.reserved += move
                free -= move
                changed.append(line)
        variant.reserved = sum(line.reserved for line in held)
        variant.waiting = sum(line.remaining - line.reserved for line in held)
    audit.bulk_save(changed, ["reserved"])
    audit.bulk_save(
        variants.values(), ["on_hand", "expected_on", "reserved", "waiting"]
    )


@transaction.atomic
def book_delivery(lines: list[dict], **fields: Any) -> Delivery:
    """Record a delivery and add its goods to the stock.

    What arrives is no longer expected, and goes to the orders that wait. It
    takes the same number of queries however many lines there are.

    Args:
        lines: The variant and quantity of each line.
        **fields: The values of the delivery.

    Returns:
        The delivery.
    """
    delivery = Delivery.objects.create(**fields)
    variants = lock([line["variant"].pk for line in lines])
    new = []
    for line in lines:
        variant = variants[line["variant"].pk]
        variant.on_hand += line["quantity"]
        variant.expected_on = None
        new.append(
            DeliveryLine(delivery=delivery, variant=variant, quantity=line["quantity"])
        )
    audit.bulk_create(DeliveryLine, new)
    allocate(variants)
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
    variants = lock([variant.pk])
    variant = variants[variant.pk]
    if variant.on_hand + quantity < 0:
        raise ValidationError({"quantity": [_("There is not that much in stock.")]})
    variant.on_hand += quantity
    allocate(variants)
    return StockCorrection.objects.create(variant=variant, quantity=quantity, **fields)
