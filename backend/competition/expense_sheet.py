"""
The sheet where the head referees and admins of an event enter the expenses
of all referees (see competition.expenses.can_download), and the log of the
entries.

The sheet lists everybody on the expense form (see expenses.build_form) with
the days they are present. Amounts are only accepted for the days a referee
is present or already has an amount for. It loads and saves with a number of
queries that does not depend on the number of referees.
"""

from datetime import datetime
from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

import audit
from audit.models import LogEntry
from competition import expense_flow
from competition import expense_math
from competition.expenses import Form
from competition.expenses import Person
from competition.expenses import build_form
from competition.models import Event
from competition.models import Expense
from competition.models import ExpenseDay
from competition.models import ExpenseSettings


def _money(amount: Decimal | None) -> str | None:
    """Write an amount for the API, null if empty."""
    return None if amount is None else f"{amount:.2f}"


def _expenses_of(event: Event) -> dict[int, Expense]:
    """Load the expenses of the event by referee, with their days.

    The event and the referees are the ones already loaded where possible,
    so that logging and descriptions don't query for each row.
    """
    found = {}
    for expense in Expense.objects.filter(event=event).prefetch_related("days"):
        expense.event = event
        found[expense.referee_id] = expense
    return found


def _split(event: Event) -> int | None:
    """Read the split of the event."""
    return (
        ExpenseSettings.objects.filter(event=event)
        .values_list("split", flat=True)
        .first()
    )


def _row(person: Person | None, expense: Expense | None, competitions: list) -> dict:
    """Describe a referee's row of the sheet.

    Args:
        person: The referee on the form; None if they dropped off it.
        expense: Their entries, if any.
        competitions: The competitions (days) of the event.

    Returns:
        The row.
    """
    amounts = (
        {d.competition_id: d.amount for d in expense.days.all()} if expense else {}
    )
    referee = person.referee if person else expense.referee
    return {
        "referee": referee.pk,
        "name": referee.name,
        "role": person.role if person else None,
        "on_form": person is not None,
        "present_days": [c.pk for c in competitions if person and c.pk in person.days],
        "iban_missing": not referee.iban,
        "travel": _money(expense.travel) if expense else None,
        "meals": _money(expense.meals) if expense else None,
        "accommodation": _money(expense.accommodation) if expense else None,
        "days": {str(pk): _money(amount) for pk, amount in amounts.items()},
        "status": expense.status if expense else None,
        "locked_fields": expense.locked_fields if expense else [],
        "iban_requested": expense.iban_requested if expense else False,
        "total": _money(expense_math.row_total(expense)) if expense else None,
    }


def load_sheet(event: Event, form: Form | None = None) -> dict:
    """Give the sheet of the event.

    Args:
        event: The event.
        form: Its expense form, built if not given.

    Returns:
        The days, the rows, the split and the sums.
    """
    form = form or build_form(event)
    existing = _expenses_of(event)
    entered = list(existing.values())
    split = _split(event)
    rows = []
    for person in form.people:
        rows.append(
            _row(person, existing.pop(person.referee.pk, None), form.competitions)
        )
    # Rows of referees who dropped off the form, e.g. after a change of the
    # attendance, are kept and flagged.
    rows += [_row(None, e, form.competitions) for e in existing.values()]
    total = expense_math.grand_total(entered)
    return {
        "event": event.pk,
        "competitions": [
            {"id": c.pk, "start": c.start.isoformat()} for c in form.competitions
        ],
        "rows": rows,
        "split": split,
        "total": _money(total),
        "share": _money(expense_math.share(total, split)),
        "rounding": _money(expense_math.rounding_difference(total, split)),
    }


def _apply(
    expense: Expense, person: Person | None, row: dict, competitions: dict
) -> tuple[set[str], list[ExpenseDay], list[ExpenseDay], list[ExpenseDay]]:
    """Copy the values of a row into the expense and its days.

    Returns:
        The names of the fields that changed ("day:<id>" for days), and the
        days to create, to update and to delete.
    """
    changed: set[str] = set()
    for name in Expense.AMOUNT_FIELDS:
        if name in row and getattr(expense, name) != row[name]:
            setattr(expense, name, row[name])
            changed.add(name)
    have = {d.competition_id: d for d in expense.days.all()} if expense.pk else {}
    for day in have.values():
        # Known already, so that logging a change doesn't query for each day.
        if day.competition_id in competitions:
            day.competition = competitions[day.competition_id]
        day.expense = expense
    allowed = (person.days if person else set()) | set(have)
    create, update, delete = [], [], []
    for item in row.get("days", []):
        pk, amount = item["competition"], item["amount"]
        if pk not in allowed:
            raise ValidationError(
                {"days": _("The referee is not present on day %(day)s.") % {"day": pk}}
            )
        day = have.get(pk)
        if amount is None:
            if day:
                delete.append(day)
                changed.add(f"day:{pk}")
        elif day is None:
            changed.add(f"day:{pk}")
            create.append(
                ExpenseDay(expense=expense, competition=competitions[pk], amount=amount)
            )
        elif day.amount != amount:
            day.amount = amount
            update.append(day)
            changed.add(f"day:{pk}")
    return changed, create, update, delete


def write_days(
    create: list[ExpenseDay], update: list[ExpenseDay], delete: list[ExpenseDay]
) -> None:
    """Save the changes of days, with one entry for each in the log.

    New days point to expenses that are saved already. Removing days is rare,
    so they are deleted one by one.
    """
    if create:
        for day in create:
            # The expense has its id now; this keeps it loaded on the day.
            day.expense = day.expense
        audit.bulk_create(ExpenseDay, create)
    if update:
        audit.bulk_save(update, ["amount"])
    for day in delete:
        day.delete()


@transaction.atomic
def save_sheet(event: Event, data: dict, now: datetime | None = None) -> dict:
    """Save the rows and the split of the sheet.

    Rows that are not in `data` and fields that are missing stay as they
    are; null clears an amount. A row that was requested or confirmed
    already goes back to "requested" when its amounts change, so that the
    referee confirms again.

    Args:
        event: The event.
        data: The validated sheet (see expense_serializers.SheetSerializer).
        now: The time, now by default.

    Returns:
        The saved sheet.

    Raises:
        ValidationError: If a referee is not on the form, or an amount is
            for a day they are not present on.
    """
    form = build_form(event)
    people = {p.referee.pk: p for p in form.people}
    competitions = {c.pk: c for c in form.competitions}
    existing = _expenses_of(event)

    new, changed_rows = [], []
    pending: list[tuple[Expense, tuple]] = []
    for row in data["rows"]:
        pk = row["referee"]
        person = people.get(pk)
        expense = existing.get(pk)
        if person is None and expense is None:
            raise ValidationError(
                {"rows": _("Referee %(referee)s is not on the form.") % {"referee": pk}}
            )
        if expense is None:
            expense = Expense(event=event, referee=person.referee)
        changed, create, update, delete = _apply(expense, person, row, competitions)
        pending.append((expense, (create, update, delete)))
        if expense.pk is None:
            new.append(expense)
        elif changed:
            expense_flow.manager_changed(expense, now)
            changed_rows.append(expense)

    if new:
        audit.bulk_create(Expense, new)
    if changed_rows:
        audit.bulk_save(
            changed_rows,
            [
                *Expense.AMOUNT_FIELDS,
                "status",
                "head_confirmed_at",
                "referee_confirmed_at",
            ],
        )
    write_days(
        [d for _expense, (create, _u, _d) in pending for d in create],
        [d for _expense, (_c, update, _d) in pending for d in update],
        [d for _expense, (_c, _u, delete) in pending for d in delete],
    )

    if "split" in data:
        settings, _created = ExpenseSettings.objects.get_or_create(event=event)
        if settings.split != data["split"]:
            settings.split = data["split"]
            settings.save()
    return load_sheet(event, form)


DEFAULT_LIMIT = 20
MAX_LIMIT = 100


def log_entries(event: Event, limit: int = DEFAULT_LIMIT, before: int | None = None):
    """List the log entries of the expenses of an event, newest first.

    Args:
        event: The event.
        limit: The page size, at most MAX_LIMIT.
        before: The id of the last entry seen, to page.

    Returns:
        The entries of one page and the id to page on with, if there are more.
    """
    limit = max(1, min(limit, MAX_LIMIT))
    types = ContentType.objects.get_for_models(
        Expense, ExpenseDay, ExpenseSettings
    ).values()
    event_type = ContentType.objects.get_for_model(Event)
    entries = LogEntry.objects.select_related("target_type", "related_type").filter(
        related_type=event_type,
        related_id=str(event.pk),
        target_type__in=list(types),
    )
    if before is not None:
        entries = entries.filter(id__lt=before)
    page = list(entries.order_by("-id")[: limit + 1])
    more = len(page) > limit
    page = page[:limit]
    return page, (page[-1].id if more else None)
