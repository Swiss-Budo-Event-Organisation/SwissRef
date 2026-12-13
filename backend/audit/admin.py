from django.contrib import admin

from audit.models import LogEntry


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    """The log, read-only."""

    list_display = ["created", "action", "target_repr", "actor_repr", "source"]
    list_filter = ["action", "source", "target_type"]
    search_fields = ["target_repr", "actor_repr"]
    date_hierarchy = "created"
    ordering = ["-id"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]
