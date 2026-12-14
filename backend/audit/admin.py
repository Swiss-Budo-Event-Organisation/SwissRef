from django.contrib import admin
from django.db.models import Model
from django.http import HttpRequest

from audit.models import LogEntry


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    """The log, read-only."""

    list_display = ["created", "action", "target_repr", "actor_repr", "source"]
    list_filter = ["action", "source", "target_type"]
    search_fields = ["target_repr", "actor_repr"]
    date_hierarchy = "created"
    ordering = ["-id"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Forbid adding entries: the log is written by the system only."""
        return False

    def has_change_permission(
        self, request: HttpRequest, obj: Model | None = None
    ) -> bool:
        """Forbid changing entries: the log is read only."""
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: Model | None = None
    ) -> bool:
        """Forbid deleting entries: the log is kept."""
        return False

    def get_readonly_fields(
        self, request: HttpRequest, obj: Model | None = None
    ) -> list[str]:
        """Show every field read only."""
        return [f.name for f in self.model._meta.fields]
