"""
Background tasks of the shop: passing invoices on to Cycle Invoice.

An invoice is made there in steps: find or create the contact, create a draft,
add the items and confirm it, and send it by e-mail. `Invoice.step` records how
far it got, so that trying again continues and never makes a second invoice.

The tool has no test system, and a confirmed or sent invoice cannot be quietly
taken back. So it stays a draft until the shop approves it, unless
CYCLE_INVOICE_AUTOMATIC is set.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import Task
from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils import translation
from django.utils.translation import gettext as _

import audit
from accounts.models import Account
from accounts.models import locale_of
from accounts.users import display_name
from helper import mail as mailing
from shop import cycle_invoice as tool
from shop.models import Invoice
from shop.models import Order

logger = logging.getLogger(__name__)

#: Days until an invoice is due.
DUE_DAYS = 30


class Stop(tool.CycleInvoiceError):
    """Something a person has to put right before it can continue."""

    def __init__(self, code: str) -> None:
        """Stop for the reason with this code."""
        super().__init__(code)
        self.code = code


def _save(invoice: Invoice, **values: object) -> None:
    """Keep what a step achieved, with its entry in the audit log."""
    for name, value in values.items():
        setattr(invoice, name, value)
    with transaction.atomic():
        audit.bulk_save([invoice], list(values))


def _load(invoice_id: int) -> Invoice | None:
    """The invoice with the total of its order as it is now."""
    from shop.invoicing import invoices

    return invoices(False).filter(pk=invoice_id).first()


def _product_ids(invoice: Invoice, language: str) -> list[str]:
    """The product of each line that is left, in the user's language.

    Raises:
        Stop: If an item has none; then nothing may be passed on.
    """
    ids = []
    for line in invoice.order.lines.all():
        if not line.remaining:
            continue
        item = line.variant.item
        product = getattr(item, f"cycle_product_{language}", None)
        product = product or item.cycle_product
        if product is None:
            raise Stop("no_product")
        ids.append(str(product))
    return ids


def _contact(invoice: Invoice) -> str:
    """Find the user in the contacts of the tool, or add them.

    The saved contact comes first, then one with exactly this name, then one
    with exactly this e-mail address.

    Returns:
        The id of the contact.

    Raises:
        Stop: If several contacts fit, so that none may be guessed.
    """
    user = invoice.order.user
    account = getattr(user, "account", None)
    email = user.email.strip().casefold()
    name = (user.first_name.casefold(), user.last_name.casefold())

    if account and account.cycle_contact_id:
        try:
            tool.request("GET", f"{tool.CONTACTS}{account.cycle_contact_id}/")
            return str(account.cycle_contact_id)
        except tool.Refused as error:
            if str(error) != "HTTP 404":
                raise

    def same_email(contact: dict) -> bool:
        return (contact.get("email") or "").strip().casefold() == email

    # The filters also find parts of names, so the results are compared.
    named = [
        contact
        for contact in tool.search(
            tool.CONTACTS,
            {
                "first_name__icontains": user.first_name,
                "last_name__icontains": user.last_name,
            },
        )
        if (contact["first_name"].casefold(), contact["last_name"].casefold()) == name
    ]
    # Another address on the only namesake can mean another person.
    matches = [c for c in named if same_email(c) or not c.get("email")]
    if len(named) != 1 or not matches:
        matches = [c for c in named if same_email(c)]
    if not matches and email:
        found = tool.search(tool.CONTACTS, {"email__icontains": user.email})
        matches = [c for c in found if same_email(c)]
    if len(matches) > 1:
        raise Stop("contacts")
    if matches:
        contact = matches[0]["id"]
    else:
        referee = getattr(user, "referee", None)
        address = referee.address if referee else None
        contact = tool.request(
            "POST",
            tool.CONTACTS,
            json={
                "last_name": user.last_name,
                "first_name": user.first_name,
                "email": user.email,
                # Telephone numbers are not passed on (see the privacy page).
                "mobile": "",
                "phone": "",
                "street": address.street if address else "",
                "number": address.house_number if address else "",
                "additional": "",
                "zip_code": address.area_code if address else "",
                "city": address.city if address else "",
                "country": (address.country if address else "") or "Switzerland",
                "tags": [],
            },
        )["id"]
    Account.objects.filter(user=user).update(cycle_contact_id=contact)
    return contact


def _document(invoice: Invoice, items: list[dict]) -> dict:
    """The invoice as the tool takes it."""
    today = timezone.localdate()
    return {
        "party": str(invoice.contact),
        "document_number": invoice.reference,
        "date": today.isoformat(),
        "due_date": (today + timedelta(days=DUE_DAYS)).isoformat(),
        "header_text": _("Order #%(number)s") % {"number": invoice.order_id},
        "footer_text": "",
        "project": None,
        "email_contact": None,
        "items": items,
    }


def _items(invoice: Invoice, ids: list[str]) -> list[dict]:
    """The lines that are left, each with its product of the tool."""
    products = {
        product: tool.request("GET", f"{tool.PRODUCTS}{product}/")
        for product in set(ids)
    }
    lines = [line for line in invoice.order.lines.all() if line.remaining]
    items = []
    for line, product in zip(lines, ids, strict=True):
        found = products[product]
        details = [line.size, line.personalisation]
        items.append(
            {
                "source_type": "product",
                "existing_item": None,
                "account": found["account_sell"],
                "product": product,
                "license": None,
                "title": found["name"],
                "description": "\n".join(
                    part for part in [found.get("description"), *details] if part
                ),
                "quantity": f"{line.remaining:.2f}",
                "price": f"{line.price:.2f}",
                "discount_value": "0.00",
                "discount_type": "percent",
            }
        )
    return items


def _issue(invoice_id: int, approved: bool) -> None:
    """Take the invoice of an order as far as it may go.

    Raises:
        CycleInvoiceError: If a call fails or a person is needed.
    """
    invoice = _load(invoice_id)
    step = invoice.step
    if step == Invoice.Step.SENT:
        return
    # Marked as invoiced by hand, or nothing is left of the order.
    if step in ("", Invoice.Step.DRAFT) and (invoice.invoiced or not invoice.total):
        return
    account = getattr(invoice.order.user, "account", None)
    language = account.language if account else ""

    with translation.override(locale_of(language)):
        if step in ("", Invoice.Step.DRAFT):
            # Nothing is passed on unless every item has a product.
            _product_ids(invoice, language)
        if step == Invoice.Step.CREATING:
            raise Stop("check_draft")
        if step == "":
            contact = _contact(invoice)
            # Claimed before the call: only one run creates, and a run that
            # ends without the answer is not repeated by guessing.
            claimed = Invoice.objects.filter(pk=invoice_id, step="").update(
                step=Invoice.Step.CREATING
            )
            if not claimed:
                return
            invoice.step, invoice.contact = Invoice.Step.CREATING, contact
            try:
                created = tool.request(
                    "POST", tool.INVOICES, json=_document(invoice, [])
                )
            except (tool.Refused, tool.Unreachable):
                Invoice.objects.filter(pk=invoice_id).update(step="")
                raise
            _save(
                invoice,
                step=Invoice.Step.DRAFT,
                contact=contact,
                external_id=created["id"],
                reference=created["document_number"],
            )
        if invoice.step == Invoice.Step.DRAFT:
            _confirm(invoice_id, language, approved)
            invoice = _load(invoice_id)
        if invoice.step == Invoice.Step.CONFIRMED:
            _send(invoice)


@transaction.atomic
def _confirm(invoice_id: int, language: str, approved: bool) -> None:
    """Bring the items of the draft up to date and, if approved, confirm it."""
    # Locking the order keeps it from changing between the two.
    list(Order.objects.filter(invoice__pk=invoice_id).select_for_update(of=("self",)))
    invoice = _load(invoice_id)
    path = f"{tool.INVOICES}{invoice.external_id}/"
    # A try whose answer was lost may have confirmed it already.
    status = tool.request("GET", path)["status"]
    if status == "draft":
        if not invoice.total:
            return
        items = _items(invoice, _product_ids(invoice, language))
        tool.request("PATCH", path, json=_document(invoice, items))
        if not approved:
            return
        tool.request("POST", f"{path}finish/")
    _save(
        invoice,
        step=Invoice.Step.CONFIRMED,
        amount=invoice.total,
        invoiced=timezone.now(),
    )


def _send(invoice: Invoice) -> None:
    """Have the tool send the invoice to the user."""
    values = {
        "name": display_name(invoice.order.user),
        "number": invoice.reference,
        "sender": settings.SHOP_ORGANISATION_NAME or "SwissRef",
    }
    message = _(
        "Dear %(name)s,\n\nPlease find attached invoice %(number)s.\n\n"
        "Kind regards\n%(sender)s"
    )
    tool.request(
        "POST",
        f"{tool.INVOICES}{invoice.external_id}/send-email/",
        json={
            "message": message % values,
            "subject": _("Invoice %(number)s") % values,
        },
    )
    _save(invoice, step=Invoice.Step.SENT)


def _undo(invoice_id: int) -> None:
    """Delete or reverse the invoice of an order of which nothing is left."""
    invoice = _load(invoice_id)
    if invoice.total or not invoice.external_id:
        return
    path = f"{tool.INVOICES}{invoice.external_id}/"
    found = tool.request("GET", path)
    if found["status"] == "draft":
        tool.request("DELETE", path)
    elif not found.get("cancelled_date"):
        date = timezone.localdate().isoformat()
        tool.request("POST", f"{path}cancel-by-reversal/", json={"date": date})
    _save(invoice, step=Invoice.Step.CANCELLED, amount=0, invoiced=timezone.now())


@shared_task(bind=True, base=Task)
def send_invoice(self: Task, invoice_id: int, approved: bool = False) -> None:
    """Pass an invoice on to Cycle Invoice, or undo it there.

    Each step is saved on its own, unlike in other tasks. A tool that cannot be
    reached is tried again with a longer wait each time. What goes wrong is
    noted on the invoice.

    Args:
        self: The task.
        invoice_id: The id of the invoice.
        approved: Whether the shop approved confirming and sending it.
    """
    if not tool.connected():
        return
    invoice = _load(invoice_id)
    if invoice is None or invoice.step == Invoice.Step.CANCELLED:
        return
    try:
        if invoice.total:
            _issue(invoice_id, approved or settings.CYCLE_INVOICE_AUTOMATIC)
        else:
            _undo(invoice_id)
    except tool.CycleInvoiceError as error:
        logger.warning("Invoice %s was not passed on: %s", invoice_id, error)
        detail = str(error) if str(error).startswith("HTTP ") else ""
        Invoice.objects.filter(pk=invoice_id).update(
            send_error=error.code, send_status=detail.removeprefix("HTTP ") or None
        )
        again = self.request.retries < mailing.MAX_RETRIES
        if isinstance(error, tool.Unreachable) and again:
            self.retry(countdown=mailing.retry_delay(self.request.retries), throw=False)
    else:
        Invoice.objects.filter(pk=invoice_id).update(send_error="", send_status=None)
