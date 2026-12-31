"""
Collecting orders at events: which events can be chosen, and the packing list
of what to take to one of them.

An order keeps its event should that stop being a collection event (unmarked,
hidden or deleted); it then counts as not chosen, and its user is asked to
choose another.
"""

import io
from dataclasses import dataclass
from xml.sax.saxutils import escape

from django.db.models import Q
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.users import display_name
from competition.models import Event
from helper.spreadsheet import set_text
from shop.models import CollectionPoint
from shop.models import Order
from shop.models import OrderLine


def is_collection(event: Event | None) -> bool:
    """Tell whether orders can be collected at the event.

    Args:
        event: The event, with its collection point loaded, or None.

    Returns:
        Whether it is an active event marked for collection.
    """
    return (
        event is not None
        and event.status == Event.Status.ACTIVE
        and getattr(event, "shop_collection", None) is not None
    )


def open_points() -> QuerySet[CollectionPoint]:
    """Give the collection events that can still be chosen, soonest first."""
    today = timezone.localdate()
    return (
        CollectionPoint.objects.filter(
            Q(order_until=None) | Q(order_until__gte=today),
            Q(event__end__date__gte=today)
            | Q(event__end=None, event__start__date__gte=today),
            event__status=Event.Status.ACTIVE,
        )
        .select_related("event")
        .order_by("event__start", "pk")
    )


@dataclass
class PackingList:
    """What to take to an event: in all, and for each order."""

    event: Event
    # (item, size, pieces)
    totals: list[tuple[str, str, int]]
    # (name, order number, [(item, size, text, ready, missing)])
    orders: list[tuple[str, int, list[tuple[str, str, str, int, int]]]]


def packing_list(event: Event) -> PackingList:
    """Collect what the open orders for the event get there.

    It takes the same number of queries however many orders there are.

    Args:
        event: The event.

    Returns:
        The list.
    """
    lines = (
        OrderLine.objects.filter(order__event=event, order__status__in=Order.OPEN)
        .select_related("order__user")
        .order_by("order__user__last_name", "order__user__first_name", "order_id", "pk")
    )
    totals: dict[tuple[str, str], int] = {}
    orders: dict[int, tuple[str, int, list]] = {}
    for line in lines:
        if not line.outstanding:
            continue
        if line.reserved:
            key = (line.name, line.size)
            totals[key] = totals.get(key, 0) + line.reserved
        order = orders.setdefault(
            line.order_id, (display_name(line.order.user), line.order_id, [])
        )
        order[2].append(
            (
                line.name,
                line.size,
                line.personalisation,
                line.reserved,
                line.outstanding - line.reserved,
            )
        )
    return PackingList(
        event,
        [(name, size, count) for (name, size), count in sorted(totals.items())],
        list(orders.values()),
    )


def _headings() -> tuple[list[str], list[str]]:
    """Give the column headings of the totals and of the orders."""
    return (
        [_("Item"), _("Size"), _("Quantity")],
        [_("Item"), _("Size"), _("Personalisation"), _("Ready"), _("Missing")],
    )


def title(listing: PackingList) -> str:
    """Give the title of the list."""
    day = timezone.localtime(listing.event.start).date()
    return _("Packing list: %(event)s, %(date)s") % {
        "event": listing.event.name,
        "date": f"{day:%d.%m.%Y}",
    }


def render_pdf(listing: PackingList) -> bytes:
    """Write the list as PDF in A4: the totals, then a block per order.

    It has the look of the SBEO's documents (see shop.letterhead).

    Args:
        listing: The list.

    Returns:
        The PDF.
    """
    from reportlab.platypus import KeepTogether
    from reportlab.platypus import Paragraph
    from reportlab.platypus import Table
    from reportlab.platypus import TableStyle

    from shop import letterhead

    styles = letterhead.styles()

    def table(rows: list[list], widths: list[float], numbers: int) -> Table:
        # The last `numbers` columns are amounts, aligned to the right.
        first_number = len(widths) - numbers
        data = [
            [
                # Text of users is escaped: paragraphs read markup.
                Paragraph(
                    escape(str(value)),
                    styles[
                        ("head" if row_number == 0 else "body")
                        if column < first_number
                        else ("head-number" if row_number == 0 else "number")
                    ],
                )
                for column, value in enumerate(row)
            ]
            for row_number, row in enumerate(rows)
        ]
        return Table(
            data,
            colWidths=[width * letterhead.WIDTH for width in widths],
            repeatRows=1,
            style=TableStyle(
                [
                    ("LINEBELOW", (0, 0), (-1, 0), 1.5, letterhead.INK),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.5, letterhead.HAIRLINE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (0, -1), 0),
                    ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
                ]
            ),
        )

    totals_head, lines_head = _headings()
    story = [Paragraph(escape(title(listing)), styles["title"])]
    if not listing.orders:
        story.append(Paragraph(_("There is nothing to take."), styles["body"]))
    if listing.totals:
        story.append(Paragraph(_("In all"), styles["heading"]))
        story.append(table([totals_head, *listing.totals], [0.6, 0.2, 0.2], 1))
    for name, number, lines in listing.orders:
        heading = _("%(name)s, order %(number)s") % {"name": name, "number": number}
        story.append(
            KeepTogether(
                [
                    Paragraph(escape(heading), styles["heading"]),
                    table([lines_head, *lines], [0.32, 0.12, 0.32, 0.12, 0.12], 2),
                ]
            )
        )
    buffer = io.BytesIO()
    letterhead.build(buffer, story, title(listing))
    return buffer.getvalue()


def render_xlsx(listing: PackingList) -> bytes:
    """Write the list as XLSX: a sheet of totals and one of the orders.

    Args:
        listing: The list.

    Returns:
        The file.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font

    workbook = Workbook()
    totals = workbook.active
    totals.title = _("In all")[:31]
    orders = workbook.create_sheet(_("Orders")[:31])
    totals_head, lines_head = _headings()

    def write(sheet, rows: list[list], widths: list[int]) -> None:
        for number, row in enumerate(rows, start=1):
            for column, value in enumerate(row, start=1):
                set_text(sheet.cell(number, column), value)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for column, width in enumerate(widths, start=1):
            sheet.column_dimensions[chr(ord("A") + column - 1)].width = width

    write(totals, [totals_head, *listing.totals], [40, 10, 10])
    rows = [[_("Name"), _("Order"), *lines_head]]
    for name, number, lines in listing.orders:
        rows += [[name, number, *line] for line in lines]
    write(orders, rows, [30, 8, 40, 10, 30, 8, 8])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
