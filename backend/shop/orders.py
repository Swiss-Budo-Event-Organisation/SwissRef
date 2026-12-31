"""
Placing, cancelling and processing orders. All of them keep the reserved stock
up to date (see shop.stock).
"""

from typing import Any
from uuid import UUID

from django.contrib.auth.models import User
from django.db import transaction
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

import audit
from competition.models import Event
from push import notify as push_notify
from shop import emails
from shop.collection import open_points
from shop.invoicing import record as record_invoice
from shop.invoicing import record_cancellation
from shop.models import Item
from shop.models import Order
from shop.models import OrderLine
from shop.models import Variant
from shop.stock import allocate
from shop.stock import lock
from shop.stock import notify_ready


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
    if item.state not in Item.ORDERABLE or not variant.active:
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


def _chosen(event: int | None) -> Event | None:
    """Give the event to collect at.

    Args:
        event: Its id, or None for none.

    Returns:
        The event.

    Raises:
        ValidationError: If it cannot be chosen.
    """
    if event is None:
        return None
    point = open_points().filter(event_id=event).first()
    if point is None:
        raise ValidationError(
            {"event": [_("This event cannot be chosen for collecting.")]}
        )
    return point.event


@transaction.atomic
def set_event(order: Order, event: int | None, by_shop: bool = False) -> None:
    """Change where an order is collected.

    Its user can while it is placed, the shop until it is completed.

    Args:
        order: The order.
        event: The id of the event, or None for none.
        by_shop: Whether those who process orders change it.

    Raises:
        ValidationError: If the order is too far or the event cannot be chosen.
    """
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status not in (Order.OPEN if by_shop else [Order.Status.PLACED]):
        raise ValidationError({"detail": _("This order can no longer be changed.")})
    order.event = _chosen(event)
    order.save(update_fields=["event", "modified"])


@transaction.atomic
def place_order(
    user: User,
    key: UUID,
    remark: str,
    rows: list[dict[str, Any]],
    event: int | None = None,
) -> tuple[Order, bool]:
    """Place an order, unless it was placed with this key before.

    It takes the same number of queries however many lines there are.

    Args:
        user: Who orders.
        key: The key the client chose for this order.
        remark: What the user wrote with it.
        rows: The variant, quantity, price and personalisation of each line.
        event: The id of the event to collect at, if chosen.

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

    order = Order.objects.create(
        user=user, key=key, remark=remark, event=_chosen(event)
    )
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
    push_notify.shop_order_placed(order.pk, user)
    return order, True


def _locked(order: Order) -> tuple[dict, Order, dict[int, OrderLine]]:
    """Lock what a change of the order touches: its variants, then itself.

    Args:
        order: The order.

    Returns:
        The variants by id, the order as it is now and its lines by id.
    """
    variants = lock(order.lines.values_list("variant_id", flat=True))
    order = (
        Order.objects.select_for_update(of=("self",))
        .select_related("user__account")
        .get(pk=order.pk)
    )
    lines = {line.pk: line for line in order.lines.select_related("order")}
    return variants, order, lines


def _settle(order: Order, lines: dict[int, OrderLine]) -> None:
    """Close an order with nothing left to hand over, and save it.

    Args:
        order: The order.
        lines: All of its lines.
    """
    if not any(line.outstanding for line in lines.values()):
        handed = any(line.handed_over for line in lines.values())
        order.status = Order.Status.COMPLETED if handed else Order.Status.CANCELLED
    order.save(update_fields=["status", "cancel_reason", "modified"])


@transaction.atomic
def cancel(
    order: Order, pieces: dict[int, int] | None = None, reason: str | None = None
) -> None:
    """Cancel pieces of an order, or all that is not handed over.

    Its user can cancel while it is placed; the shop, with a reason, until it
    is completed. An order with nothing left is closed.

    Args:
        order: The order.
        pieces: How many pieces to cancel of each line, by id; None for all.
        reason: Why the shop cancels; None if the user does.

    Raises:
        ValidationError: If the order is too far, or the pieces are not there
            to cancel.
    """
    variants, order, lines = _locked(order)
    allowed = [Order.Status.PLACED] if reason is None else Order.OPEN
    if order.status not in allowed:
        raise ValidationError({"detail": _("This order can no longer be cancelled.")})
    if pieces is None:
        pieces = {
            pk: line.outstanding for pk, line in lines.items() if line.outstanding
        }
    for pk, quantity in pieces.items():
        line = lines.get(pk)
        if line is None or quantity > line.outstanding:
            raise ValidationError(
                {"detail": _("There is not that much left to cancel.")}
            )
        line.cancelled += quantity
        line.reserved = min(line.reserved, line.outstanding)
        line.pieces = quantity
    audit.bulk_save([lines[pk] for pk in pieces], ["cancelled", "reserved"])
    if reason is not None:
        order.cancel_reason = reason
        emails.order_cancelled(order, [lines[pk] for pk in pieces], reason)
    _settle(order, lines)
    allocate(variants)
    record_cancellation(order)


@transaction.atomic
def start(order: Order) -> None:
    """Take up a placed order, after which its user cannot cancel it.

    Args:
        order: The order.

    Raises:
        ValidationError: If the order is not placed.
    """
    _variants, order, _lines = _locked(order)
    if order.status != Order.Status.PLACED:
        raise ValidationError({"detail": _("This order is not waiting to start.")})
    order.status = Order.Status.IN_PROGRESS
    order.save(update_fields=["status", "modified"])
    record_invoice(order)
    notify_ready([order.pk])


@transaction.atomic
def hand_over(order: Order, pieces: dict[int, int] | None = None) -> None:
    """Record pieces given to the user; with all of them it is completed.

    Args:
        order: The order.
        pieces: How many pieces of each line, by id; None for all at hand.

    Raises:
        ValidationError: If the order is not in progress, or the pieces are
            not at hand.
    """
    variants, order, lines = _locked(order)
    if order.status != Order.Status.IN_PROGRESS:
        raise ValidationError({"detail": _("This order is not in progress.")})
    if pieces is None:
        pieces = {pk: line.reserved for pk, line in lines.items() if line.reserved}
    if not pieces:
        raise ValidationError({"detail": _("Nothing is ready to hand over.")})
    for pk, quantity in pieces.items():
        line = lines.get(pk)
        if line is None or quantity > line.reserved:
            raise ValidationError({"detail": _("That much is not ready.")})
        line.reserved -= quantity
        line.handed_over += quantity
        variant = variants[line.variant_id]
        if not variant.item.made_to_order:
            variant.on_hand -= quantity
    audit.bulk_save([lines[pk] for pk in pieces], ["reserved", "handed_over"])
    _settle(order, lines)
    allocate(variants)
