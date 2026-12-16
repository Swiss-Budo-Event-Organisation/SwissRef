"""
The steps of the confirmation of expenses (see competition.expense_flow) as
the API takes them: the head referees and admins ask for confirmation,
confirm a change of the referee or reopen a row; the referee changes their
unlocked fields, enters their IBAN if asked and confirms.
"""

from datetime import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

import audit
from competition import expense_flow
from competition import expense_sheet
from competition.expenses import Form
from competition.expenses import build_form
from competition.models import Event
from competition.models import Expense
from push import tasks as push_tasks

STATE_FIELDS = [
    "status",
    "locked_fields",
    "iban_requested",
    "requested_at",
    "head_confirmed_at",
    "referee_confirmed_at",
]


def _flow_errors(error: expense_flow.ExpenseFlowError) -> ValidationError:
    """Turn a refused step into an answer of 400.

    Only an ExpenseFlowError, a UserFacingError with a sentence written for
    the user, is shown; any other exception is not caught here and ends in
    the error log with a generic answer.
    """
    return ValidationError({"detail": error.message})


def _row_of(event: Event, referee_id: int) -> Expense:
    """Find a row of the event, with its days and referee.

    Raises:
        ValidationError: If the referee has none.
    """
    expense = (
        Expense.objects.filter(event=event, referee_id=referee_id)
        .select_related("referee__user")
        .prefetch_related("days")
        .first()
    )
    if expense is None:
        raise ValidationError({"detail": _("There are no expenses of this referee.")})
    expense.event = event
    return expense


@transaction.atomic
def request_confirmation(
    event: Event, data: dict, now: datetime | None = None
) -> list[Expense]:
    """Ask referees to confirm their expenses.

    Args:
        event: The event.
        data: The validated request (see expense_serializers.RequestSerializer).
        now: The time, now by default.

    Returns:
        The rows asked, to tell their referees.

    Raises:
        ValidationError: If a referee has no row with an amount, or there is
            nobody to ask.
    """
    now = now or timezone.now()
    rows = Expense.objects.filter(event=event).select_related("referee__user")
    if not data["all"]:
        rows = rows.filter(referee_id__in=data["referees"])
    rows = list(rows.prefetch_related("days"))
    if not data["all"] and len(rows) != len(set(data["referees"])):
        raise ValidationError({"referees": _("Some referees have no expenses.")})
    if not rows:
        raise ValidationError({"detail": _("There are no expenses to confirm.")})
    asked = []
    for expense in rows:
        expense.event = event
        names = expense_flow.field_names(expense)
        locked = [n for n in data["locked_fields"] if n in names]
        ask_iban = data["ask_iban"] and not expense.referee.iban
        expense_flow.request_confirmation(expense, locked, ask_iban, now)
        asked.append(expense)
    audit.bulk_save(asked, STATE_FIELDS)
    ids = [e.pk for e in asked]
    # Written and sent in the background, once the change is saved.
    transaction.on_commit(lambda: push_tasks.notify_expenses_requested.delay(ids))
    return asked


@transaction.atomic
def head_confirm(event: Event, referee_id: int, now: datetime | None = None) -> Expense:
    """Confirm the change a referee made to their row.

    Raises:
        ValidationError: If there is nothing to confirm.
    """
    expense = _row_of(event, referee_id)
    try:
        expense_flow.head_confirm(expense, now)
    except expense_flow.ExpenseFlowError as error:
        raise _flow_errors(error) from None
    audit.bulk_save([expense], STATE_FIELDS)
    return expense


@transaction.atomic
def reopen(event: Event, referee_id: int, now: datetime | None = None) -> Expense:
    """Unlock a confirmed row; the referee confirms again.

    Raises:
        ValidationError: If the row is not confirmed.
    """
    expense = _row_of(event, referee_id)
    try:
        expense_flow.reopen(expense, now)
    except expense_flow.ExpenseFlowError as error:
        raise _flow_errors(error) from None
    audit.bulk_save([expense], STATE_FIELDS)
    return expense


def own_view(event: Event, expense: Expense, form: Form | None = None) -> dict:
    """Describe the row of the referee for them.

    Args:
        event: The event.
        expense: Their row.
        form: The expense form of the event, built if not given.

    Returns:
        The row as on the sheet, with the days of the event.
    """
    form = form or build_form(event)
    person = next((p for p in form.people if p.referee.pk == expense.referee_id), None)
    return {
        "event": event.pk,
        "competitions": [
            {"id": c.pk, "start": c.start.isoformat()} for c in form.competitions
        ],
        **expense_sheet._row(person, expense, form.competitions),
    }


@transaction.atomic
def save_own(
    event: Event, expense: Expense, data: dict, now: datetime | None = None
) -> dict:
    """Save what the referee changed of their row and their IBAN.

    Only fields that are not locked may change. A change needs the head
    referee's confirmation before the row is locked.

    Args:
        event: The event.
        expense: The row of the referee, with its days.
        data: The validated input (see expense_serializers.OwnSerializer).
        now: The time, now by default.

    Returns:
        The row as the referee sees it.

    Raises:
        ValidationError: If a locked field changes, the row is closed, or an
            IBAN was not asked for.
    """
    expense.event = event
    form = build_form(event)
    person = next((p for p in form.people if p.referee.pk == expense.referee_id), None)
    competitions = {c.pk: c for c in form.competitions}
    if "iban" in data and not expense.iban_requested:
        raise ValidationError({"iban": _("You were not asked for your IBAN.")})
    changed, create, update, delete = expense_sheet._apply(
        expense, person, data, competitions
    )
    try:
        expense_flow.referee_changed(expense, changed, now)
    except expense_flow.ExpenseFlowError as error:
        raise _flow_errors(error) from None
    if changed:
        audit.bulk_save([expense], [*Expense.AMOUNT_FIELDS, *STATE_FIELDS])
        expense_sheet.write_days(create, update, delete)
        transaction.on_commit(
            lambda: push_tasks.notify_expenses_changed.delay(expense.pk)
        )
    if "iban" in data:
        expense.referee.iban = data["iban"]
        expense.referee.save(update_fields=["iban"])
    return own_view(event, expense, form)


@transaction.atomic
def confirm_own(event: Event, expense: Expense, now: datetime | None = None) -> dict:
    """Confirm the amounts as the referee.

    Raises:
        ValidationError: If nothing is to confirm, or the IBAN that was asked
            for is missing.
    """
    expense.event = event
    if expense.iban_requested and not expense.referee.iban:
        raise ValidationError({"iban": _("Enter your IBAN first.")})
    try:
        expense_flow.referee_confirm(expense, now)
    except expense_flow.ExpenseFlowError as error:
        raise _flow_errors(error) from None
    audit.bulk_save([expense], STATE_FIELDS)
    return own_view(event, expense)
