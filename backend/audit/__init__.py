"""
An audit log of changes to chosen models (issue 141).

    audit.register(Model, exclude=[...], related="parent")  # or @audit.audited()
    with audit.scope(actor=user, source="system"): ...       # scripts
    audit.bulk_update(queryset, field=value)                 # instead of update()
    audit.purge(user)                                        # when anonymising

Importing this package loads no models; the functions that need them import
them when called.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING
from typing import Any

from django.db.models import Model
from django.db.models import QuerySet

from audit.context import scope
from audit.context import suppressed
from audit.registry import audited
from audit.registry import register

if TYPE_CHECKING:
    from audit.models import LogEntry

__all__ = [
    "audited",
    "bulk_create",
    "bulk_update",
    "purge",
    "record_anonymised",
    "register",
    "scope",
    "suppressed",
]


def bulk_update(queryset: QuerySet, **changes: Any) -> int:
    """Update the queryset and log an entry for each changed object.

    Args:
        queryset: The objects to change.
        **changes: The fields and their new values.

    Returns:
        The number of rows changed.
    """
    from audit import bulk

    return bulk.bulk_update(queryset, **changes)


def bulk_create(model: type[Model], objs: Iterable[Model], **kwargs: Any) -> list:
    """Create the objects and log an entry for each.

    Args:
        model: The model of the objects.
        objs: The objects to create.
        **kwargs: Arguments of bulk_create.

    Returns:
        The created objects.
    """
    from audit import bulk

    return bulk.bulk_create(model, objs, **kwargs)


def purge(*objects: Any) -> int:
    """Delete the log entries about the objects, see audit.anonymise.purge.

    Args:
        *objects: The objects to purge from the log.

    Returns:
        How many entries were deleted.
    """
    from audit import anonymise as module

    return module.purge(*objects)


def record_anonymised(obj: Model, how: str = "") -> LogEntry | None:
    """Record that an object was anonymised, see audit.anonymise.

    Args:
        obj: The anonymised object.
        how: How the object was anonymised.

    Returns:
        The log entry, None if changes are not recorded.
    """
    from audit import anonymise as module

    return module.record_anonymised(obj, how)
