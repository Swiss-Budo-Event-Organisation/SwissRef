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
from django.db.models import F
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

import audit
from shop import emails
from shop.models import Delivery
from shop.models import DeliveryLine
from shop.models import Item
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
            wanted = line.outstanding - line.reserved
            move = min(free, wanted) if free > 0 else max(free, -line.reserved)
            if move:
                line.reserved += move
                free -= move
                changed.append(line)
        variant.reserved = sum(line.reserved for line in held)
        variant.waiting = sum(line.outstanding - line.reserved for line in held)
    audit.bulk_save(changed, ["reserved"])
    audit.bulk_save(
        variants.values(), ["on_hand", "expected_on", "reserved", "waiting"]
    )
    _mark_out_of_stock(variants.values())
    notify_ready(
        {
            line.order_id
            for held in by_variant.values()
            for line in held
            if line.order.status == Order.Status.IN_PROGRESS
            and not line.order.ready_sent
        }
    )


def _mark_out_of_stock(variants: Iterable[Variant]) -> None:
    """Set the items of the variants to out of stock, or back to available.

    An item is out of stock while none of its active sizes has a piece free.
    Unavailable and hidden items, and made-to-order ones, stay as they are.

    Args:
        variants: The variants whose stock changed, as saved.
    """
    ids = {v.item_id for v in variants if not v.item.made_to_order}
    # Locked so that two bookings of different sizes see each other's.
    items = list(
        Item.objects.select_for_update()
        .filter(pk__in=ids, state__in=Item.ORDERABLE)
        .order_by("pk")
    )
    if not items:
        return
    sizes = Variant.objects.filter(item__in=items, active=True)
    stocked = set(sizes.values_list("item_id", flat=True))
    free = set(
        sizes.filter(on_hand__gt=F("reserved")).values_list("item_id", flat=True)
    )
    changed = []
    for item in items:
        state = Item.State.AVAILABLE
        if item.pk in stocked and item.pk not in free:
            state = Item.State.OUT_OF_STOCK
        if item.state != state:
            item.state = state
            changed.append(item)
    audit.bulk_save(changed, ["state"])


def notify_ready(ids: Iterable[int]) -> None:
    """Tell those whose order in progress is now all there that they can have it.

    Each order is told of once.

    Args:
        ids: The ids of the orders that may have become ready.
    """
    if not ids:
        return
    waiting = OrderLine.objects.filter(
        quantity__gt=F("cancelled") + F("handed_over") + F("reserved")
    )
    ready = list(
        Order.objects.filter(
            pk__in=ids, status=Order.Status.IN_PROGRESS, ready_sent=False
        )
        .exclude(pk__in=waiting.values("order_id"))
        .select_related("user__account", "event__shop_collection")
        .prefetch_related("lines")
    )
    if not ready:
        return
    for order in ready:
        order.ready_sent = True
        emails.order_ready(order)
    audit.bulk_save(ready, ["ready_sent"])


@transaction.atomic
def book_delivery(lines: list[dict], **fields: Any) -> Delivery:
    """Record a delivery and add its goods to the stock.

    What arrives is no longer expected, and goes to the orders that wait.
    Made-to-order goods go to the order line they were made for. It takes the
    same number of queries however many lines there are.

    Args:
        lines: The variant and quantity of each line; for made-to-order goods
            also the order line.
        **fields: The values of the delivery.

    Returns:
        The delivery.

    Raises:
        ValidationError: If more arrives for an order line than it waits for.
    """
    delivery = Delivery.objects.create(**fields)
    variants = lock([line["variant"].pk for line in lines])
    wanted = [line["order_line"].pk for line in lines if line.get("order_line")]
    ordered = (
        OrderLine.objects.filter(order__status__in=Order.OPEN)
        .select_related("order")
        .in_bulk(wanted)
    )
    new, arrived = [], []
    for line in lines:
        variant = variants[line["variant"].pk]
        quantity = line["quantity"]
        order_line = None
        if line.get("order_line"):
            order_line = ordered.get(line["order_line"].pk)
            if (
                order_line is None
                or quantity > order_line.outstanding - order_line.reserved
            ):
                raise ValidationError(
                    {"lines": [_("The order does not wait for that many.")]}
                )
            order_line.reserved += quantity
            arrived.append(order_line)
        else:
            variant.on_hand += quantity
        variant.expected_on = None
        new.append(
            DeliveryLine(
                delivery=delivery,
                variant=variant,
                order_line=order_line,
                quantity=quantity,
            )
        )
    audit.bulk_create(DeliveryLine, new)
    audit.bulk_save(arrived, ["reserved"])
    _set_available(
        {line.variant.item_id for line in new if not line.variant.item.made_to_order}
    )
    allocate(variants)
    return delivery


def _set_available(ids: set[int]) -> None:
    """Make those of the items available that are unavailable.

    Args:
        ids: The ids of the items.
    """
    items = list(Item.objects.filter(pk__in=ids, state=Item.State.UNAVAILABLE))
    for item in items:
        item.state = Item.State.AVAILABLE
    audit.bulk_save(items, ["state"])


@transaction.atomic
def book_correction(
    variant: Variant, quantity: int, available: bool | None = None, **fields: Any
) -> StockCorrection:
    """Record a correction and apply it to the stock.

    Args:
        variant: The variant.
        quantity: What to add, or to take away if negative.
        available: Whether to make the item available or unavailable as well;
            None to leave that. A hidden item stays hidden.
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
    if available is True:
        _set_available({variant.item_id})
    elif available is False:
        item = Item.objects.get(pk=variant.item_id)
        if item.state in Item.ORDERABLE:
            item.state = Item.State.UNAVAILABLE
            item.save(update_fields=["state", "modified"])
    allocate(variants)
    return StockCorrection.objects.create(variant=variant, quantity=quantity, **fields)
