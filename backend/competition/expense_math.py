"""
The sums of the expense form: the total of a referee, the grand total and
the share when the total is split (see competition.models.ExpenseSettings).
Amounts are Swiss francs with two decimals; the share is rounded to
half a franc.
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP
from decimal import Decimal

from competition.models import Expense

# The share of a split is rounded to this amount.
SHARE_STEP = Decimal("0.50")
CENTS = Decimal("0.01")
DASH = "\N{EN DASH}"


def combined(accommodation: Decimal | None, meals: Decimal | None) -> Decimal | None:
    """Add accommodation and meals, which share a column on the form.

    Args:
        accommodation: The accommodation costs, if any.
        meals: The meals, if any.

    Returns:
        The sum, or None if both are empty.
    """
    if accommodation is None and meals is None:
        return None
    return (accommodation or Decimal(0)) + (meals or Decimal(0))


def row_total(expense: Expense) -> Decimal:
    """Add everything a referee claims.

    Uses the prefetched `days` of the expense, so it does not query for each
    row when they were loaded together.

    Args:
        expense: The expense.

    Returns:
        The sum of travel, meals, accommodation and all days.
    """
    amounts = [getattr(expense, name) for name in Expense.AMOUNT_FIELDS]
    amounts += [day.amount for day in expense.days.all()]
    return sum((a for a in amounts if a is not None), Decimal(0))


def grand_total(expenses: Iterable[Expense]) -> Decimal:
    """Add the totals of all referees."""
    return sum((row_total(e) for e in expenses), Decimal(0))


def share(total: Decimal, split: int | None) -> Decimal:
    """Divide the total among the payers.

    Args:
        total: The grand total.
        split: The number of payers; without it nothing is divided.

    Returns:
        The share, rounded to half a franc (halves round up).
    """
    if not split or split < 2:
        return total
    return (total / split / SHARE_STEP).quantize(
        Decimal(1), rounding=ROUND_HALF_UP
    ) * SHARE_STEP


def rounding_difference(total: Decimal, split: int | None) -> Decimal:
    """Tell by how much the shares together differ from the total.

    Args:
        total: The grand total.
        split: The number of payers.

    Returns:
        Shares times payers minus the total; positive if they exceed it.
    """
    if not split or split < 2:
        return Decimal(0)
    return share(total, split) * split - total


def display(amount: Decimal | None) -> str:
    """Write an amount for the form.

    Args:
        amount: The amount.

    Returns:
        Empty for none, a dash for zero, otherwise with two decimals.
    """
    if amount is None:
        return ""
    if amount == 0:
        return DASH
    return f"{amount.quantize(CENTS):.2f}"
