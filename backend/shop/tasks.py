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
from decimal import Decimal

from celery import Task
from celery import shared_task
from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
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

#: How long one run may hold an invoice, and another waits to look again.
LOCK_SECONDS = 10 * 60
BUSY_SECONDS = 10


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
        Stop: If a line has VAT, which is not passed on yet, or an item has no
            product; then nothing may be passed on.
    """
    ids = []
    for line in invoice.order.lines.all():
        if not line.remaining:
            continue
        if line.vat_percent:
            raise Stop("vat")
        item = line.variant.item
        product = getattr(item, f"cycle_product_{language}", None)
        product = product or item.cycle_product
        if product is None:
            raise Stop("no_product")
        ids.append(str(product))
    return ids


def candidates(user: User) -> tuple[str | None, list[dict]]:
    """Search the contacts of the tool that could be the user.

    Those with exactly their name or e-mail address count; the filters of the
    tool also find parts of them.

    Args:
        user: The user.

    Returns:
        The id of the only contact that is them for certain, if there is one,
        and all that could be them.
    """
    email = user.email.strip().casefold()
    name = (user.first_name.casefold(), user.last_name.casefold())

    def same_email(contact: dict) -> bool:
        return bool(email) and (contact.get("email") or "").strip().casefold() == email

    def same_name(contact: dict) -> bool:
        return (
            contact["first_name"].casefold(),
            contact["last_name"].casefold(),
        ) == name

    params = {
        "first_name__icontains": user.first_name,
        "last_name__icontains": user.last_name,
    }
    named = [c for c in tool.search(tool.CONTACTS, params) if same_name(c)]
    # Another address on the only namesake can mean another person.
    sure = [c for c in named if same_email(c) or not c.get("email")]
    if len(named) == 1 and sure:
        return sure[0]["id"], sure
    mailed = []
    if email:
        found = tool.search(tool.CONTACTS, {"email__icontains": user.email})
        mailed = [c for c in found if same_email(c)]
    everyone = list({c["id"]: c for c in named + mailed}.values())
    both = [c for c in named if same_email(c)]
    for sure in (both, mailed):
        if len(sure) == 1:
            return sure[0]["id"], everyone
    return None, everyone


def create_contact(user: User) -> str:
    """Add the user to the contacts of the tool.

    Returns:
        The id of the new contact.
    """
    referee = getattr(user, "referee", None)
    address = referee.address if referee else None
    return tool.request(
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
            # The tool takes no longer postal code.
            "zip_code": address.area_code[:12] if address else "",
            "city": address.city if address else "",
            "country": (address.country if address else "") or "Switzerland",
            "tags": [],
        },
    )["id"]


def set_contact(user: User, contact: str | None) -> None:
    """Change or clear the saved contact of a user, with its log entry.

    Args:
        user: The user.
        contact: The id of the contact in the tool, or None.
    """
    account = Account.objects.filter(user=user).first()
    if account is None:
        return
    account.cycle_contact_id = contact
    with transaction.atomic():
        audit.bulk_save([account], ["cycle_contact_id"])


def remember_contact(invoice: Invoice, contact: str, new: bool) -> None:
    """Keep the contact of the user for this and later invoices."""
    set_contact(invoice.order.user, contact)
    Invoice.objects.filter(pk=invoice.pk).update(new_contact=new)


def _contact(invoice: Invoice) -> str:
    """The contact of the user: the saved one, else the one found, else a new one.

    Returns:
        The id of the contact.

    Raises:
        Stop: If it is not certain which contact is theirs.
    """
    user = invoice.order.user
    account = getattr(user, "account", None)
    if account and account.cycle_contact_id:
        try:
            tool.request("GET", f"{tool.CONTACTS}{account.cycle_contact_id}/")
            return str(account.cycle_contact_id)
        except tool.Refused as error:
            if str(error) != "HTTP 404":
                raise
    contact, others = candidates(user)
    new = contact is None and not others
    if contact is None:
        if others:
            raise Stop("contacts")
        contact = create_contact(user)
    remember_contact(invoice, contact, new)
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
    confirmed = step in (Invoice.Step.CONFIRMED, Invoice.Step.SENT)
    # Items were cancelled since it was confirmed.
    changed = confirmed and invoice.total != invoice.amount
    if step == Invoice.Step.SENT and not (changed and approved):
        return
    # Marked as invoiced by hand, or nothing is left of the order.
    if step in ("", Invoice.Step.DRAFT) and (invoice.invoiced or not invoice.total):
        return
    # Correcting a confirmed invoice needs the approval as well.
    if changed and not approved:
        return
    account = getattr(invoice.order.user, "account", None)
    language = account.language if account else ""

    with translation.override(locale_of(language)):
        if step in ("", Invoice.Step.DRAFT) or changed:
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
        if invoice.step == Invoice.Step.DRAFT or changed:
            _confirm(invoice_id, language, approved)
            invoice = _load(invoice_id)
        if invoice.step == Invoice.Step.CONFIRMED:
            _send(invoice)


@transaction.atomic
def _confirm(invoice_id: int, language: str, approved: bool) -> None:
    """Bring the items of the draft up to date and, if approved, confirm it.

    A confirmed invoice of which items were cancelled is reopened first.
    """
    # Locking the order keeps it from changing between the calls.
    list(Order.objects.filter(invoice__pk=invoice_id).select_for_update(of=("self",)))
    invoice = _load(invoice_id)
    path = f"{tool.INVOICES}{invoice.external_id}/"
    # A try whose answer was lost may have confirmed it already.
    found = tool.request("GET", path)
    status = found["status"]
    if invoice.step != Invoice.Step.DRAFT:
        if status != "draft":
            if Decimal(found.get("paid_sum") or 0) > 0:
                raise Stop("paid")
            tool.request("POST", f"{path}reset-to-draft/")
            status = "draft"
        _save(invoice, step=Invoice.Step.DRAFT, invoiced=None)
    if status == "draft":
        if not invoice.total:
            return
        items = _items(invoice, _product_ids(invoice, language))
        _set_lines(invoice, path, items)
        if not approved:
            return
        tool.request("POST", f"{path}finish/")
    _save(
        invoice,
        step=Invoice.Step.CONFIRMED,
        amount=invoice.total,
        invoiced=timezone.now(),
    )


def _lines(items: list[dict]) -> list[tuple]:
    """What the lines of an invoice say, to compare them."""
    return sorted(
        (
            str(item["product"]),
            (item.get("description") or "").strip(),
            Decimal(item["quantity"]),
            Decimal(item["price"]),
        )
        for item in items
    )


def _key(item: dict) -> tuple[str, str, Decimal]:
    """What a line of an invoice is of, whatever its quantity."""
    description = (item.get("description") or "").strip()
    return str(item["product"]), description, Decimal(item["price"])


def _set_lines(invoice: Invoice, path: str, items: list[dict]) -> None:
    """Make the lines of the draft those of the order.

    What the draft has is kept: only the quantity is changed, lines of which
    nothing is left are removed, and missing ones are added. So a try whose
    answer was lost adds nothing twice.

    Args:
        invoice: The invoice.
        path: Its path in the tool.
        items: The lines it shall have.

    Raises:
        Stop: If the draft does not show these lines and their sum afterwards.
    """
    found = tool.request("GET", path)["items"]
    missing = list(items)
    kept = 0
    # Equal lines first, so that the same product twice is not mixed up.
    unmatched = []
    for line in found:
        same = next((i for i in missing if _lines([i]) == _lines([line])), None)
        if same is None:
            unmatched.append(line)
        else:
            missing.remove(same)
            kept += 1
    for line in unmatched:
        item = next((i for i in missing if _key(i) == _key(line)), None)
        if item is None:
            tool.request("DELETE", f"{tool.LINES}{line['id']}/")
        else:
            changes = {"quantity": item["quantity"]}
            tool.request("PATCH", f"{tool.LINES}{line['id']}/", json=changes)
            missing.remove(item)
            kept += 1
    if missing:
        tool.request("PATCH", path, json=_document(invoice, missing))
        # Where that replaced the lines, those kept have to be sent along.
        if kept and len(tool.request("GET", path)["items"]) != len(items):
            tool.request("PATCH", path, json=_document(invoice, items))
    made = tool.request("GET", path)
    total = Decimal(made["total_sum"])
    if _lines(made["items"]) != _lines(items) or total != invoice.total:
        raise Stop("mismatch")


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
def send_invoice(
    self: Task, invoice_id: int, approved: bool = False, waited: bool = False
) -> None:
    """Pass an invoice on to Cycle Invoice, or undo it there.

    Each step is saved on its own, unlike in other tasks. Only one run at a time
    works on an invoice; another one waits, so that two approvals do not send it
    twice. A tool that cannot be reached is tried again with a longer wait each
    time. What goes wrong is noted on the invoice.

    Args:
        self: The task.
        invoice_id: The id of the invoice.
        approved: Whether the shop approved confirming and sending it.
        waited: Whether it had to wait for another run.
    """
    if not tool.connected():
        return
    lock = f"cycle-invoice:invoice:{invoice_id}"
    if not cache.add(lock, True, LOCK_SECONDS):
        send_invoice.apply_async((invoice_id, approved, True), countdown=BUSY_SECONDS)
        return
    try:
        unreachable = _run(invoice_id, approved, waited)
    finally:
        cache.delete(lock)
    if unreachable and self.request.retries < mailing.MAX_RETRIES:
        self.retry(countdown=mailing.retry_delay(self.request.retries), throw=False)


def _run(invoice_id: int, approved: bool, waited: bool) -> bool:
    """Do the work of send_invoice while no other run does.

    Returns:
        Whether the tool could not be reached, so that it is worth trying again.
    """
    invoice = _load(invoice_id)
    if invoice is None or invoice.step == Invoice.Step.CANCELLED:
        return False
    # The run waited for may have sent it without getting the answer.
    if waited and invoice.send_error == "unknown":
        return False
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
        return isinstance(error, tool.Unreachable)
    else:
        Invoice.objects.filter(pk=invoice_id).update(send_error="", send_status=None)
    return False
