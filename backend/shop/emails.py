"""The e-mails of the shop, in the language of their recipient."""

from django.conf import settings
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import translation
from django.utils.translation import gettext as _

from accounts.models import user_language
from accounts.users import display_name
from shop.models import Order


def order_placed(order: Order) -> None:
    """Confirm the order to who placed it, once it is saved.

    Args:
        order: The order.
    """
    from accounts.tasks import send_plain_mail

    user = order.user
    if not user.email:
        return
    with translation.override(user_language(user)):
        language = (translation.get_language() or "")[:2]
        lines = list(order.lines.all())
        for line in lines:
            line.shown_name = getattr(line, f"name_{language}", "") or line.name
        context = {
            "name": display_name(user),
            "number": order.pk,
            "lines": lines,
            "total": sum(line.price * line.quantity for line in lines),
            "url": f"{settings.FRONTEND_URL}/shop/orders",
        }
        subject = _("Your order %(number)s") % {"number": order.pk}
        body = render_to_string("shop/order_placed.txt", context)
        html = render_to_string(
            "shop/order_placed.html",
            {**context, "frontend_url": settings.FRONTEND_URL},
        )
    address = user.email
    transaction.on_commit(
        lambda: send_plain_mail.delay(subject, body, [address], html=html)
    )
