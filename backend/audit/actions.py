"""Hooks that classify a change, for `audit.register(..., action=...)`."""

from collections.abc import Callable
from typing import Any

from audit.models import LogEntry

Action = LogEntry.Action


def soft_delete(old: dict, new: dict, created: bool) -> str | None:
    """For models with `deleted_at`: setting it deletes, clearing restores."""
    if created or "deleted_at" not in new:
        return None
    if old.get("deleted_at") is None and new["deleted_at"] is not None:
        return Action.DELETED
    if old.get("deleted_at") is not None and new["deleted_at"] is None:
        return Action.RESTORED
    return None


def status(
    archived: Any, deleted: Any = None, field: str = "status"
) -> Callable[[dict, dict, bool], str | None]:
    """Make a classifier of status changes.

    For models with a status: moving into `archived` archives, into `deleted`
    deletes; leaving either restores.

    Args:
        archived: The status value that means archived.
        deleted: The status value that means deleted, if the model has one.
        field: The name of the status field.

    Returns:
        A function that gives the action of a change, or None if it is
        none of these.
    """

    def classify(old: dict, new: dict, created: bool) -> str | None:
        if created or field not in new:
            return None
        before, after = old.get(field), new[field]
        if before == after:
            return None
        if after == archived:
            return Action.ARCHIVED
        if deleted is not None and after == deleted:
            return Action.DELETED
        if before in (archived, deleted):
            return Action.RESTORED
        return None

    return classify
