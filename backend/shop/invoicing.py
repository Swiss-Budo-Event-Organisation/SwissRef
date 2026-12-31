"""
What the shop asks of the invoicing: an order is to be invoiced once the shop
starts it. Without a connection to an invoicing tool (see shop.tasks), the
invoices are made by hand from the export and marked here. What is cancelled
after that shows as an amount to credit.
"""

from __future__ import annotations

import io
from collections.abc import Iterable
from decimal import Decimal

from django.db import transaction
from django.db.models import DecimalField
from django.db.models import F
from django.db.models import QuerySet
from django.db.models import Sum
from django.db.models import Value
from django.db.models.functions import Coalesce
from django.db.models.functions import Round
from django.utils import formats
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

import audit
from accounts.users import display_name
from helper.spreadsheet import set_text
from shop.cycle_invoice import connected
from shop.models import Invoice
from shop.models import Order
from shop.tasks import send_invoice

_AMOUNT = DecimalField(max_digits=10, decimal_places=2)


def record(order: Order) -> None:
    """Note that an order is to be invoiced.

    Args:
        order: The order the shop started.
    """
    invoice, created = Invoice.objects.get_or_create(order=order)
    if created:
        pass_on(invoice.pk)


def pass_on(invoice_id: int, approved: bool = False) -> None:
    """Queue an invoice for Cycle Invoice, if it is connected.

    Args:
        invoice_id: The id of the invoice.
        approved: Whether the shop approved confirming and sending it.
    """
    if connected():
        # Robust: the order goes on even if the task cannot be queued.
        transaction.on_commit(
            lambda: send_invoice.delay(invoice_id, approved), robust=True
        )


def record_cancellation(order: Order) -> None:
    """Have the invoice of an order undone once nothing is left of it.

    A part that is cancelled stays as an amount to credit by hand.

    Args:
        order: The order something was cancelled of.
    """
    invoice = Invoice.objects.filter(order=order).exclude(external_id=None).first()
    if invoice and not any(line.remaining for line in order.lines.all()):
        pass_on(invoice.pk)


def invoices(open_only: bool) -> QuerySet:
    """Give the invoices, each with the total of its order as it is now.

    Args:
        open_only: Only those where the total differs from what was invoiced,
            or that could not be passed on to the invoicing tool.

    Returns:
        The invoices with `total`, their order, its user and lines.
    """
    lines = F("order__lines__quantity") - F("order__lines__cancelled")
    queryset = (
        Invoice.objects.annotate(
            # Rounded, as SQLite adds decimals as floating point numbers.
            total=Round(
                Coalesce(
                    Sum(F("order__lines__price") * lines, output_field=_AMOUNT),
                    Value(Decimal(0)),
                    output_field=_AMOUNT,
                ),
                2,
            )
        )
        .select_related("order__user__account", "order__user__referee__address")
        .prefetch_related("order__lines__variant__item")
        .order_by("order_id")
    )
    return queryset.exclude(total=F("amount"), send_error="") if open_only else queryset


@transaction.atomic
def mark_invoiced(entries: Iterable[dict]) -> None:
    """Record that orders were invoiced, or credited, up to their total.

    Args:
        entries: For each the invoice (`id`), the `total` the user saw and,
            if given, the `reference` of what was made.

    Raises:
        ValidationError: If a total is no longer the one seen.
    """
    wanted = {entry["id"]: entry for entry in entries}
    # Locking the orders keeps them from being cancelled meanwhile.
    orders = Order.objects.filter(invoice__pk__in=wanted).order_by("pk")
    list(orders.select_for_update(of=("self",)))
    found = {invoice.pk: invoice for invoice in invoices(False).filter(pk__in=wanted)}
    now = timezone.now()
    changed = []
    for pk, entry in wanted.items():
        invoice = found.get(pk)
        if invoice is None or invoice.total != entry["total"]:
            raise ValidationError(
                {"detail": _("An order has changed meanwhile. Check the amounts.")}
            )
        if invoice.total == invoice.amount:
            continue
        changed.append(invoice)
        invoice.amount = invoice.total
        invoice.reference = entry.get("reference") or invoice.reference
        invoice.invoiced = now
        # Done by hand: what went wrong with the tool no longer matters.
        invoice.send_error, invoice.send_status = "", None
    audit.bulk_save(
        changed, ["amount", "reference", "invoiced", "send_error", "send_status"]
    )


def _address(invoice: Invoice) -> str:
    """The address of the user on one line, if they have a profile with one."""
    referee = getattr(invoice.order.user, "referee", None)
    address = referee.address if referee else None
    return str(address).strip(", ") if address else ""


def render_xlsx(listing: list[Invoice]) -> bytes:
    """Write invoices as XLSX: a sheet of amounts and one of the order lines.

    Args:
        listing: The invoices, as `invoices` gives them.

    Returns:
        The file.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font

    workbook = Workbook()
    amounts = workbook.active
    amounts.title = _("Invoices")[:31]
    lines = workbook.create_sheet(_("Order lines")[:31])

    def write(sheet, rows: list[list], widths: list[int]) -> None:
        for number, row in enumerate(rows, start=1):
            for column, value in enumerate(row, start=1):
                set_text(sheet.cell(number, column), value)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for column, width in enumerate(widths, start=1):
            sheet.column_dimensions[chr(ord("A") + column - 1)].width = width

    rows = [
        [
            _("Order"),
            _("Name"),
            _("E-mail address"),
            _("Address"),
            _("Ordered on"),
            _("Total (CHF)"),
            _("Invoiced (CHF)"),
            _("Due (CHF)"),
            _("Invoice number"),
        ]
    ]
    for invoice in listing:
        order = invoice.order
        rows.append(
            [
                order.pk,
                display_name(order.user),
                order.user.email,
                _address(invoice),
                formats.date_format(timezone.localtime(order.created), "d.m.Y"),
                invoice.total,
                invoice.amount,
                invoice.total - invoice.amount,
                invoice.reference,
            ]
        )
    write(amounts, rows, [8, 30, 30, 45, 12, 12, 14, 12, 18])
    rows = [
        [
            _("Order"),
            _("Item"),
            _("Size"),
            _("Personalisation"),
            _("Quantity"),
            _("Price (CHF)"),
            _("Total (CHF)"),
            _("Rate (%)"),
        ]
    ]
    for invoice in listing:
        rows += [
            [
                invoice.order_id,
                line.name,
                line.size,
                line.personalisation,
                line.remaining,
                line.price,
                line.price * line.remaining,
                line.vat_percent,
            ]
            for line in invoice.order.lines.all()
            if line.remaining
        ]
    write(lines, rows, [8, 40, 10, 30, 10, 12, 12, 9])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
