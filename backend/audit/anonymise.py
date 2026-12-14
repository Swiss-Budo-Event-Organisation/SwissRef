"""
Removing entries when a user is anonymised, and the one entry that stays.

Entries about the objects are deleted, entries they made as the actor stay
but lose the name. This is the only way to delete or change entries; on
PostgreSQL the trigger of migration 0002 allows it only inside this block.
"""

from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.db import models
from django.db import transaction
from django.db.models import Model

from audit import signals
from audit.models import LogEntry

DELETED_USER = "Deleted user"


def _allow(on: bool) -> None:
    """Allow or forbid purging the log for the current transaction.

    Only PostgreSQL guards the log against deletion.

    Args:
        on: Whether to allow it.
    """
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('audit.allow_purge', %s, true)",
                ["on" if on else "off"],
            )


@transaction.atomic
def purge(*objects: Any) -> int:
    """Delete the log entries about the objects.

    The entries about them as target or as parent are deleted, and the name
    is stripped from the entries the user objects made.

    Args:
        *objects: The objects to purge from the log.

    Returns:
        How many entries were deleted.
    """
    from django.contrib.auth.models import User

    query = models.Q()
    for obj in objects:
        ctype = ContentType.objects.get_for_model(obj)
        pk = str(obj.pk)
        query |= models.Q(target_type=ctype, target_id=pk)
        query |= models.Q(related_type=ctype, related_id=pk)
    deleted = 0
    _allow(True)
    try:
        if query:
            deleted = models.QuerySet.delete(LogEntry.objects.filter(query))[0]
        users = [o.pk for o in objects if isinstance(o, User)]
        if users:
            models.QuerySet.update(
                LogEntry.objects.filter(actor_id__in=users),
                actor=None,
                actor_repr=DELETED_USER,
            )
    finally:
        _allow(False)
    return deleted


def record_anonymised(obj: Model, how: str = "") -> LogEntry | None:
    """Record that an object was anonymised.

    The entry stays, and tells when and how, without details. It is not
    attached to the purged name.

    Args:
        obj: The anonymised object.
        how: How the object was anonymised.

    Returns:
        The log entry, None if changes are not recorded.
    """
    return signals.write(
        obj,
        LogEntry.Action.ANONYMISED,
        [{"field": "", "label": how, "old": None, "new": None}] if how else [],
        target_repr=DELETED_USER,
    )
