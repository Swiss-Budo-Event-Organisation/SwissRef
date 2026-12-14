from collections.abc import Iterable
from typing import Any
from typing import NoReturn

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Model
from django.utils.translation import gettext_lazy as _


class ImmutableError(Exception):
    """A log entry was changed or deleted."""


class LogEntryQuerySet(models.QuerySet):
    """Entries can be added and read; changing them is refused."""

    def update(self, **kwargs: Any) -> NoReturn:
        """Refuse: log entries cannot be changed.

        Raises:
            ImmutableError: Always.
        """
        raise ImmutableError("Log entries cannot be changed.")

    def bulk_update(
        self,
        objs: Iterable[Model],
        fields: Iterable[str],
        batch_size: int | None = None,
    ) -> NoReturn:
        """Refuse: log entries cannot be changed.

        Args:
            objs: Not used.
            fields: Not used.
            batch_size: Not used.

        Raises:
            ImmutableError: Always.
        """
        raise ImmutableError("Log entries cannot be changed.")

    def delete(self) -> NoReturn:
        """Refuse: log entries cannot be deleted.

        Raises:
            ImmutableError: Always.
        """
        raise ImmutableError("Log entries cannot be deleted.")

    def update_or_create(self, *args: Any, **kwargs: Any) -> NoReturn:
        """Refuse: log entries cannot be changed.

        Args:
            *args: Not used.
            **kwargs: Not used.

        Raises:
            ImmutableError: Always.
        """
        raise ImmutableError("Log entries cannot be changed.")


class LogEntry(models.Model):
    """
    One change to an audited object: what, who, when and from where.

    Entries are written in the transaction of the change they describe and
    are immutable afterwards. Only `audit.purge` removes them (when a user
    is anonymised).
    """

    class Action(models.TextChoices):
        CREATED = "created", _("Created")
        UPDATED = "updated", _("Updated")
        ARCHIVED = "archived", _("Archived")
        RESTORED = "restored", _("Restored")
        DELETED = "deleted", _("Deleted")
        ANONYMISED = "anonymised", _("Anonymised")

    class Source(models.TextChoices):
        API = "api", _("App")
        ADMIN = "admin", _("Admin")
        TASK = "task", _("Background task")
        SYSTEM = "system", _("System")

    created = models.DateTimeField(auto_now_add=True, db_index=True)
    action = models.CharField(max_length=16, choices=Action.choices, db_index=True)
    target_type = models.ForeignKey(
        ContentType, on_delete=models.PROTECT, related_name="+"
    )
    target_id = models.CharField(max_length=64)
    # A snapshot, so the entry stays readable after the object is deleted.
    target_repr = models.TextField(blank=True)
    # The parent whose page shows the entry as well.
    related_type = models.ForeignKey(
        ContentType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    related_id = models.CharField(max_length=64, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    actor_repr = models.CharField(max_length=255, blank=True)
    source = models.CharField(max_length=8, choices=Source.choices, db_index=True)
    task = models.CharField(max_length=255, blank=True)
    # [{"field", "label", "old", "new"}] (and "added"/"removed" for m2m).
    changes = models.JSONField(default=list, blank=True)
    # Shared by the entries of one request, task or script run.
    batch_id = models.UUIDField(db_index=True)

    objects = LogEntryQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]
        verbose_name = _("log entry")
        verbose_name_plural = _("log entries")
        indexes = [
            models.Index(
                fields=["target_type", "target_id", "-id"], name="audit_target_idx"
            ),
            models.Index(
                fields=["related_type", "related_id", "-id"], name="audit_related_idx"
            ),
        ]

    def __str__(self) -> str:
        """Describe the entry by action and target."""
        return f"{self.get_action_display()} {self.target_repr}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Save a new entry.

        Args:
            *args: Arguments of the save.
            **kwargs: Keyword arguments of the save.

        Raises:
            ImmutableError: If the entry exists already.
        """
        if not self._state.adding:
            raise ImmutableError("Log entries cannot be changed.")
        return super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> NoReturn:
        """Refuse: log entries cannot be deleted.

        Args:
            *args: Not used.
            **kwargs: Not used.

        Raises:
            ImmutableError: Always.
        """
        raise ImmutableError("Log entries cannot be deleted.")
