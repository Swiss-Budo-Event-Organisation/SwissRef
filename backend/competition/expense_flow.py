"""
How an expense row is confirmed. Both the head referee (or an admin) and the
referee concerned approve it:

- Sending a request for confirmation counts as the approval of the head
  referee. The referee then confirms the amounts as they are, which locks
  the row (CONFIRMED), or changes the fields that are not locked.
- A change by the referee needs the head referee's confirmation before the
  row is locked: it is REFEREE_CHANGED until then.
- A change of a requested or confirmed row by the head referee asks the
  referee again.

`locked_fields` holds "travel", "meals", "accommodation" and "day:<id>" of
the fields the referee may not change.
"""

from datetime import datetime
from decimal import Decimal

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from api.errors import UserFacingError
from competition.models import Expense

Status = Expense.Status


class ExpenseFlowError(UserFacingError):
    """A step that the status of the row or the locks do not allow.

    The message is shown to the user (see UserFacingError).
    """


def field_names(expense: Expense) -> set[str]:
    """Name the fields of the row that can be locked."""
    return set(Expense.AMOUNT_FIELDS) | {
        f"day:{d.competition_id}" for d in expense.days.all()
    }


def request_confirmation(
    expense: Expense,
    locked_fields: list[str] | None = None,
    ask_iban: bool = False,
    now: datetime | None = None,
) -> Expense:
    """Ask the referee to confirm, with the head referee's approval.

    Args:
        expense: The expense; it is not saved.
        locked_fields: The fields the referee may not change.
        ask_iban: Whether the referee is asked for their IBAN.
        now: The time, now by default.

    Returns:
        The expense.
    """
    now = now or timezone.now()
    expense.status = Status.REQUESTED
    expense.locked_fields = sorted(set(locked_fields or []))
    expense.iban_requested = ask_iban
    expense.requested_at = now
    expense.head_confirmed_at = now
    expense.referee_confirmed_at = None
    return expense


def manager_changed(expense: Expense, now: datetime | None = None) -> Expense:
    """Note that the head referee changed a row that was requested already.

    A draft stays a draft. Otherwise the referee has to confirm again.
    """
    if expense.status == Status.DRAFT:
        return expense
    expense.status = Status.REQUESTED
    expense.head_confirmed_at = now or timezone.now()
    expense.referee_confirmed_at = None
    return expense


def referee_changed(
    expense: Expense, changed: set[str], now: datetime | None = None
) -> Expense:
    """Apply a change of the referee to the status.

    Args:
        expense: The expense; it is not saved.
        changed: The names of the fields the referee changed.
        now: The time, now by default.

    Returns:
        The expense.

    Raises:
        ExpenseFlowError: If nothing was requested, or a locked or unknown
            field changed, or the row is confirmed.
    """
    if expense.status in (Status.DRAFT, Status.CONFIRMED):
        raise ExpenseFlowError(_("The expenses cannot be changed now."))
    locked = set(expense.locked_fields) & changed
    if locked:
        raise ExpenseFlowError(
            _("These fields are locked: %(fields)s")
            % {"fields": ", ".join(sorted(locked))}
        )
    if changed:
        expense.status = Status.REFEREE_CHANGED
        expense.referee_confirmed_at = now or timezone.now()
        expense.head_confirmed_at = None
    return expense


def referee_confirm(expense: Expense, now: datetime | None = None) -> Expense:
    """Confirm the amounts as the referee.

    Raises:
        ExpenseFlowError: If confirmation was not requested.
    """
    if expense.status not in (Status.REQUESTED, Status.REFEREE_CHANGED):
        raise ExpenseFlowError(_("There is nothing to confirm."))
    expense.referee_confirmed_at = expense.referee_confirmed_at or (
        now or timezone.now()
    )
    return _settle(expense)


def head_confirm(expense: Expense, now: datetime | None = None) -> Expense:
    """Confirm the amounts as the head referee, after a change of the referee.

    Raises:
        ExpenseFlowError: If the row was not changed by the referee.
    """
    if expense.status != Status.REFEREE_CHANGED:
        raise ExpenseFlowError(_("There is nothing to confirm."))
    expense.head_confirmed_at = now or timezone.now()
    return _settle(expense)


def reopen(expense: Expense, now: datetime | None = None) -> Expense:
    """Unlock a confirmed row; the referee has to confirm it again."""
    if expense.status != Status.CONFIRMED:
        raise ExpenseFlowError(_("The expenses are not confirmed."))
    return manager_changed(expense, now)


def _settle(expense: Expense) -> Expense:
    """Lock the row once both have approved."""
    if expense.referee_confirmed_at and expense.head_confirmed_at:
        expense.status = Status.CONFIRMED
    return expense


def check_amount(value: Decimal | None) -> Decimal | None:
    """Make sure an amount is not negative.

    Raises:
        ExpenseFlowError: If it is.
    """
    if value is not None and value < 0:
        raise ExpenseFlowError(_("Amounts cannot be negative."))
    return value
