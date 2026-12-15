"""
The expense form of an event: a sheet for the referees' travel,
accommodation and meal costs, as a PDF to print and fill in by hand and as an
XLSX file to edit.

The form lists the referees by role, head referee first, each section by
surname. It has one cell per competition day and cost, greyed out for the
days a referee is not invited to, a total and a signature. Until the
attendance of a competition is recorded, everyone invited in the invitation
sent last counts for it; afterwards only those who attended. The bank
details (IBAN) are left out unless asked for: the form is handed to the
organiser for payment.

The invitors of the event's competitions, their head referees and the admins
of the event may download it (see `can_download`).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
from typing import TYPE_CHECKING

from django.utils import formats
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _

from competition.attendance import ADDED_STATUSES
from competition.attendance import Row
from competition.attendance import name_key
from competition.grades import is_event_admin
from competition.grades import is_head_referee_of_event
from competition.models import Application
from competition.models import Competition
from competition.models import Event
from competition.models import Expense
from competition.models import Invitation
from competition.models import InvitedReferee
from competition.permissions import can_invite
from referee.models import Referee

if TYPE_CHECKING:
    from django.contrib.auth.models import User

    from helper.models import Address

Role = InvitedReferee.Role
Status = Application.Status

# The sections of the form, in order.
ROLE_ORDER = [
    Role.HEAD_REFEREE,
    Role.OBSERVER,
    Role.REFEREE,
    Role.EXAM_CANDIDATE,
    Role.CANDIDATE,
    Role.SPORT_COMMISSIONER,
]

# Statuses that show the attendance of a competition was recorded.
RECORDED = (Status.PARTICIPATED, Status.NOSHOW)


def can_download(user: User, event: Event) -> bool:
    """Tell whether the user may download the expense form of the event.

    Staff members and the admins of the event, the invitors of its
    competitions and its head referees may.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user may.
    """
    if not user.is_authenticated or not user.is_active:
        return False
    if is_event_admin(user, event) or is_head_referee_of_event(user, event):
        return True
    return any(can_invite(user, c) for c in event.competitions.all())


def can_manage(user: User, event: Event) -> bool:
    """Tell whether the user may enter the expenses of all referees.

    That is the same as downloading the form (see `can_download`): staff
    members and the admins of the event, the invitors of its competitions
    and its head referees. They also see the log of the entries.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user may.
    """
    return can_download(user, event)


def own_expense(user: User, event: Event) -> Expense | None:
    """Find the expenses a referee may see and edit of themselves.

    A referee gets access once confirmation was requested; before that the
    row is a draft of the head referee.

    Args:
        user: The user.
        event: The event.

    Returns:
        The expense, or None if the user has none they may see.
    """
    if not user.is_authenticated or not user.is_active:
        return None
    return (
        Expense.objects.filter(event=event, referee__user=user)
        .exclude(status=Expense.Status.DRAFT)
        .select_related("referee__user")
        .prefetch_related("days")
        .first()
    )


@dataclass
class Person:
    referee: Referee
    role: str
    # The competitions (days) the referee is listed for.
    days: set[int] = field(default_factory=set)


@dataclass
class Section:
    role: str
    label: str
    people: list[Person]


@dataclass
class Form:
    event: Event
    competitions: list[Competition]
    sections: list[Section]
    include_iban: bool

    @property
    def people(self) -> list[Person]:
        """Give everybody on the form, section by section."""
        return [person for section in self.sections for person in section.people]


def people_by_competition(
    competitions: list[Competition],
) -> dict[int, list[tuple[Referee, str]]]:
    """List the referees and their roles at each of the competitions.

    These are the referees invited in the invitation sent last, or once the
    attendance is recorded those who attended. It reads all competitions at
    once, so the number of queries doesn't depend on their number (see
    attendance.attendance_rows for a single competition).

    Args:
        competitions: The competitions.

    Returns:
        The referees with their roles, by the id of the competition.
    """
    latest: dict[int, int] = {}
    # The invitation sent last comes first for each competition.
    for pk, competition_id in (
        Invitation.objects.filter(competition__in=competitions, sent__isnull=False)
        .order_by("-sent")
        .values_list("pk", "competition_id")
    ):
        latest.setdefault(competition_id, pk)
    competition_of = {pk: competition_id for competition_id, pk in latest.items()}

    rows: dict[int, list[Row]] = {competition.pk: [] for competition in competitions}
    invited_ids = set()
    for invited in InvitedReferee.objects.filter(
        invitation__in=latest.values()
    ).select_related("application__user__user", "application__user__address"):
        competition_id = competition_of[invited.invitation_id]
        rows[competition_id].append(Row(invited.application, invited.role, True))
        invited_ids.add(invited.application_id)
    added = (
        Application.objects.filter(
            competition__in=competitions, status__in=ADDED_STATUSES
        )
        .exclude(pk__in=invited_ids)
        .select_related("user__user", "user__address")
    )
    for application in added:
        rows[application.competition_id].append(Row(application, Role.REFEREE, False))

    people = {}
    for competition_id, competition_rows in rows.items():
        if any(row.application.status in RECORDED for row in competition_rows):
            competition_rows = [
                row
                for row in competition_rows
                if row.application.status == Status.PARTICIPATED
            ]
        people[competition_id] = [(row.referee, row.role) for row in competition_rows]
    return people


def build_form(event: Event, include_iban: bool = False) -> Form:
    """The form of the event; `include_iban` adds the bank details."""
    competitions = list(
        event.competitions.select_related("event").order_by("start", "pk")
    )
    people: dict[int, Person] = {}
    in_competition = people_by_competition(competitions)
    for competition in competitions:
        for referee, role in in_competition[competition.pk]:
            person = people.setdefault(referee.pk, Person(referee, role))
            # A referee with several roles is listed under the first one.
            if ROLE_ORDER.index(role) < ROLE_ORDER.index(person.role):
                person.role = role
            person.days.add(competition.pk)
    sections = []
    for role in ROLE_ORDER:
        members = sorted(
            (p for p in people.values() if p.role == role),
            key=lambda p: name_key(p.referee),
        )
        if members:
            sections.append(Section(role, str(Role(role).label), members))
    return Form(event, competitions, sections, include_iban)


def filename(event: Event, extension: str) -> str:
    """Make the file name of the expense form.

    It starts with the event's start date so that downloads sort by date,
    then the event's name: 2027-03-14_expenses-swiss-open-2027.pdf.

    Args:
        event: The event.
        extension: The file extension, without the dot.

    Returns:
        The file name.
    """
    name = slugify(event.name) or event.slug
    return f"{timezone.localtime(event.start):%Y-%m-%d}_expenses-{name}.{extension}"


def _date(moment: datetime | None, pattern: str = "d.m.Y") -> str:
    """Format a moment in local time.

    Args:
        moment: The moment, if any.
        pattern: The date format.

    Returns:
        The text, empty without a moment.
    """
    return formats.date_format(timezone.localtime(moment), pattern) if moment else ""


def _address(address: Address) -> str:
    """The address on one line, without the comma of a missing country."""
    return str(address).strip(", ") if address is not None else ""


def event_lines(event: Event) -> list[tuple[str, str]]:
    """The event details at the top of the form, as label and value."""
    start = _date(event.start)
    end = _date(event.end)
    lines = [
        (_("Event"), event.name),
        (_("Date"), f"{start} \N{EN DASH} {end}" if end and end != start else start),
    ]
    location = event.location
    place = ", ".join(
        part for part in (location.name, _address(location.address)) if part
    )
    lines.append((_("Location"), place))
    return lines


def day_label(competition: Competition) -> str:
    """Make the label of a competition's day.

    Args:
        competition: The competition.

    Returns:
        Weekday, day and month of its start.
    """
    return _date(competition.start, "D d.m.")


def costs() -> list[str]:
    """The columns for costs that don't depend on the day."""
    return [_("Travel"), _("Accommodation / meals")]


def person_cells(person: Person, include_iban: bool) -> list[str]:
    """Name, address and, if asked for, the bank details (the role is the section)."""
    referee = person.referee
    cells = [referee.name, _address(referee.address)]
    if include_iban:
        cells.append(referee.iban)
    return cells


def fixed_headers(include_iban: bool) -> list[str]:
    """Give the headings of the columns before the days.

    Args:
        include_iban: Whether the form has the bank details.

    Returns:
        The headings.
    """
    headers = [_("Name"), _("Address")]
    if include_iban:
        headers.append(_("Bank details (IBAN)"))
    return headers


def render_pdf(form: Form) -> bytes:
    """The form as PDF in landscape A4."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.pagesizes import landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph
    from reportlab.platypus import SimpleDocTemplate
    from reportlab.platypus import Spacer
    from reportlab.platypus import Table
    from reportlab.platypus import TableStyle

    styles = getSampleStyleSheet()
    # Lines break at spaces only, never inside a word.
    cell = ParagraphStyle(
        "cell", parent=styles["Normal"], fontSize=7, leading=8.5, splitLongWords=0
    )
    head = ParagraphStyle(
        "head", parent=cell, fontName="Helvetica-Bold", alignment=TA_CENTER
    )
    title = ParagraphStyle("title", parent=styles["Title"], fontSize=15, leading=18)

    margin = 10 * mm
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title=_("Expense form: %(event)s") % {"event": form.event.name},
    )

    days = form.competitions
    n_days = max(len(days), 1)
    iban = form.include_iban
    n_fixed = 2 + (1 if iban else 0)
    # Fixed widths; what is left goes to the cost columns.
    widths = [40 * mm, 60 * mm] + ([42 * mm] if iban else [])
    total_width = 16 * mm
    signature_width = 28 * mm
    rest = doc.width - sum(widths) - total_width - signature_width
    cost_width = max(rest / (len(costs()) + n_days), 22 * mm)
    widths += [cost_width] * (len(costs()) + n_days) + [total_width, signature_width]

    top = [Paragraph(h, head) for h in fixed_headers(iban)]
    for name in costs():
        top.append(Paragraph(name, head))
    top.append(Paragraph(_("Referee expenses"), head))
    top += [""] * (n_days - 1)
    top += [Paragraph(_("Total"), head), Paragraph(_("Signature"), head)]
    second = [""] * (n_fixed + len(costs()))
    second += [Paragraph(day_label(d), head) for d in days] or [""]
    second += ["", ""]
    data = [top, second]

    n_cols = len(widths)
    day_start = n_fixed + len(costs())
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#e8e8e8")),
        ("SPAN", (day_start, 0), (day_start + n_days - 1, 0)),
    ]
    for col in [*range(day_start), n_cols - 2, n_cols - 1]:
        style.append(("SPAN", (col, 0), (col, 1)))

    row_heights = [None, None]
    for section in form.sections:
        index = len(data)
        data.append([Paragraph(f"<b>{section.label}</b>", cell)] + [""] * (n_cols - 1))
        style += [
            ("SPAN", (0, index), (-1, index)),
            ("BACKGROUND", (0, index), (-1, index), colors.HexColor("#f4f4f4")),
        ]
        row_heights.append(None)
        for person in section.people:
            index = len(data)
            row = [Paragraph(text, cell) for text in person_cells(person, iban)]
            row += [""] * len(costs())
            for j, day in enumerate(days):
                row.append("")
                if day.pk not in person.days:
                    col = day_start + j
                    style.append(
                        ("BACKGROUND", (col, index), (col, index), colors.lightgrey)
                    )
            if not days:
                row.append("")
            row += ["", ""]
            data.append(row)
            row_heights.append(9 * mm)

    table = Table(data, colWidths=widths, rowHeights=row_heights, repeatRows=2)
    table.setStyle(TableStyle(style))

    details = [
        Paragraph(f"<b>{label}:</b> {value}", styles["Normal"])
        for label, value in event_lines(form.event)
    ]
    story = [Paragraph(_("Expense form"), title), *details, Spacer(1, 5 * mm), table]
    doc.build(story)
    return buffer.getvalue()


def render_xlsx(form: Form) -> bytes:
    """The form as XLSX file, with the totals as formulas."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment
    from openpyxl.styles import Font
    from openpyxl.styles import PatternFill
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = _("Expenses")[:31]
    bold = Font(bold=True)
    centre = Alignment(horizontal="center", vertical="center", wrap_text=True)
    grey = PatternFill("solid", fgColor="D9D9D9")
    header_fill = PatternFill("solid", fgColor="E8E8E8")

    row = 1
    sheet.cell(row, 1, _("Expense form")).font = Font(bold=True, size=14)
    row += 1
    for label, value in event_lines(form.event):
        sheet.cell(row, 1, label).font = bold
        sheet.cell(row, 2, value)
        row += 1
    row += 1

    days = form.competitions
    n_days = max(len(days), 1)
    fixed = fixed_headers(form.include_iban)
    n_fixed = len(fixed)
    n_costs = len(costs())
    day_start = n_fixed + n_costs + 1
    total_col = day_start + n_days
    top, sub = row, row + 1
    single = [*fixed, *costs()]
    for col, text in enumerate(single, start=1):
        sheet.cell(top, col, text)
        sheet.merge_cells(start_row=top, start_column=col, end_row=sub, end_column=col)
    sheet.cell(top, day_start, _("Referee expenses"))
    if n_days > 1:
        sheet.merge_cells(
            start_row=top,
            start_column=day_start,
            end_row=top,
            end_column=day_start + n_days - 1,
        )
    for j, day in enumerate(days):
        sheet.cell(sub, day_start + j, day_label(day))
    for col, text in ((total_col, _("Total")), (total_col + 1, _("Signature"))):
        sheet.cell(top, col, text)
        sheet.merge_cells(start_row=top, start_column=col, end_row=sub, end_column=col)
    for r in (top, sub):
        for col in range(1, total_col + 2):
            cell = sheet.cell(r, col)
            cell.font = bold
            cell.alignment = centre
            cell.fill = header_fill
    row = sub + 1

    first_cost = get_column_letter(n_fixed + 1)
    for section in form.sections:
        sheet.cell(row, 1, section.label).font = bold
        row += 1
        for person in section.people:
            for col, text in enumerate(person_cells(person, form.include_iban), 1):
                sheet.cell(row, col, text)
            for j, day in enumerate(days):
                if day.pk not in person.days:
                    sheet.cell(row, day_start + j).fill = grey
            last = get_column_letter(total_col - 1)
            sheet.cell(row, total_col, f"=SUM({first_cost}{row}:{last}{row})")
            row += 1

    for col in range(1, total_col + 2):
        letter = get_column_letter(col)
        if col <= n_fixed:
            sheet.column_dimensions[letter].width = (22, 40, 28)[col - 1]
        elif col == total_col + 1:
            sheet.column_dimensions[letter].width = 24
        else:
            sheet.column_dimensions[letter].width = 14
    sheet.freeze_panes = sheet.cell(sub + 1, 2)
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
