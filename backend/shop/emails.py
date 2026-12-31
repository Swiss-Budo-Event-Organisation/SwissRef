"""The e-mails of the shop, in the language of their recipient."""

from typing import Any

from django.conf import settings
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from accounts.models import user_language
from accounts.users import display_name
from shop.collection import is_collection
from shop.models import Order


def _send(order: Order, template: str, subject: str, **context: Any) -> None:
    """Queue an e-mail about the order to who placed it, once all is saved.

    Args:
        order: The order.
        template: Name of the e-mail's templates.
        subject: The subject, with a place for the number of the order.
        **context: What else the templates show; lines default to those of
            the order.
    """
    from accounts.tasks import send_plain_mail

    user = order.user
    if not user.email:
        return
    with translation.override(user_language(user)):
        language = (translation.get_language() or "")[:2]
        lines = context.get("lines", list(order.lines.all()))
        for line in lines:
            line.shown_name = getattr(line, f"name_{language}", "") or line.name
        context = {
            "name": display_name(user),
            "number": order.pk,
            "url": f"{settings.FRONTEND_URL}/shop/orders",
            **context,
            "lines": lines,
        }
        subject = str(subject) % {"number": order.pk}
        body = render_to_string(f"shop/{template}.txt", context)
        html = render_to_string(
            f"shop/{template}.html",
            {**context, "frontend_url": settings.FRONTEND_URL},
        )
    address = user.email
    transaction.on_commit(
        lambda: send_plain_mail.delay(subject, body, [address], html=html)
    )


def order_placed(order: Order) -> None:
    """Confirm the order.

    Args:
        order: The order.
    """
    lines = list(order.lines.all())
    total = sum(line.price * line.quantity for line in lines)
    _send(order, "order_placed", _("Your order %(number)s"), lines=lines, total=total)


def order_ready(order: Order) -> None:
    """Say that the goods of the order can be collected.

    Args:
        order: The order.
    """
    lines = []
    for line in order.lines.all():
        if line.outstanding:
            line.pieces = line.outstanding
            lines.append(line)
    _send(
        order,
        "order_ready",
        _("Your order %(number)s is ready"),
        lines=lines,
        event=order.event if is_collection(order.event) else None,
    )


def order_cancelled(order: Order, lines: list, reason: str) -> None:
    """Say what the shop cancelled of the order, and why.

    Args:
        order: The order.
        lines: The lines cancelled from, each with the pieces cancelled.
        reason: Why.
    """
    _send(
        order,
        "order_cancelled",
        _("Cancelled from your order %(number)s"),
        lines=lines,
        reason=reason,
    )
