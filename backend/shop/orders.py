"""
Placing and cancelling orders. Both keep the reserved stock up to date (see
shop.stock).
"""

from typing import Any
from uuid import UUID

from django.contrib.auth.models import User
from django.db import transaction
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

import audit
from shop import emails
from shop.models import Item
from shop.models import Order
from shop.models import OrderLine
from shop.models import Variant
from shop.stock import allocate
from shop.stock import lock


def _problem(variant: Variant | None, row: dict) -> str | None:
    """Tell why the line cannot be ordered.

    Args:
        variant: The variant asked for, None if there is no such one.
        row: The line as sent.

    Returns:
        The reason, or None if it can be ordered.
    """
    if variant is None or variant.item.state == Item.State.HIDDEN:
        return _("An item is no longer available.")
    item = variant.item
    values = {"name": str(variant)}
    text = row["personalisation"]
    if item.state != Item.State.AVAILABLE or not variant.active:
        return _("%(name)s is not available at the moment.") % values
    if row["price"] != item.price:
        return _("The price of %(name)s has changed. Check it and order again.") % (
            values
        )
    if item.personalised and not text:
        return _("Enter the text for %(name)s.") % values
    if text and not item.personalised:
        return _("%(name)s cannot be personalised.") % values
    if len(text) > item.personalisation_max_length:
        return _("The text for %(name)s is too long.") % values
    return None


@transaction.atomic
def place_order(
    user: User, key: UUID, remark: str, rows: list[dict[str, Any]]
) -> tuple[Order, bool]:
    """Place an order, unless it was placed with this key before.

    It takes the same number of queries however many lines there are.

    Args:
        user: Who orders.
        key: The key the client chose for this order.
        remark: What the user wrote with it.
        rows: The variant, quantity, price and personalisation of each line.

    Returns:
        The order, and whether it is new.

    Raises:
        ValidationError: If a line cannot be ordered.
    """
    # Locked before looking for the key: a second request waits for the first.
    variants = lock({row["variant"] for row in rows})
    order = Order.objects.filter(user=user, key=key).first()
    if order is not None:
        return order, False
    problems = [_problem(variants.get(row["variant"]), row) for row in rows]
    problems = list(dict.fromkeys(filter(None, problems)))
    if problems:
        raise ValidationError({"lines": problems})

    order = Order.objects.create(user=user, key=key, remark=remark)
    lines = []
    for row in rows:
        variant = variants[row["variant"]]
        item = variant.item
        lines.append(
            OrderLine(
                order=order,
                variant=variant,
                name=item.name,
                name_de=item.name_de,
                name_fr=item.name_fr,
                size=variant.size,
                price=item.price,
                vat_percent=item.vat_rate.rate,
                personalisation=row["personalisation"],
                quantity=row["quantity"],
            )
        )
    audit.bulk_create(OrderLine, lines)
    allocate(variants)
    emails.order_placed(order)
    return order, True


@transaction.atomic
def cancel(order: Order, pieces: dict[int, int] | None = None) -> None:
    """Cancel pieces of a placed order, or all of it.

    An order with nothing left is cancelled.

    Args:
        order: The order.
        pieces: How many pieces to cancel of each line, by id; None for all.

    Raises:
        ValidationError: If the order is in progress or further, or the pieces
            are not there to cancel.
    """
    variants = lock(order.lines.values_list("variant_id", flat=True))
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != Order.Status.PLACED:
        raise ValidationError({"detail": _("This order can no longer be cancelled.")})
    lines = {line.pk: line for line in order.lines.select_related("order")}
    if pieces is None:
        pieces = {pk: line.remaining for pk, line in lines.items() if line.remaining}
    for pk, quantity in pieces.items():
        line = lines.get(pk)
        if line is None or quantity > line.remaining:
            raise ValidationError(
                {"detail": _("There is not that much left to cancel.")}
            )
        line.cancelled += quantity
        line.reserved = min(line.reserved, line.remaining)
    audit.bulk_save([lines[pk] for pk in pieces], ["cancelled", "reserved"])
    if not any(line.remaining for line in lines.values()):
        order.status = Order.Status.CANCELLED
    order.save(update_fields=["status", "modified"])
    allocate(variants)
