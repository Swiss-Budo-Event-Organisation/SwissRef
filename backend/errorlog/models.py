from django.conf import settings
from django.db import models
from django.utils import timezone


class ErrorLog(models.Model):
    """An unexpected error of a request, kept for staff members.

    The user of the request never sees more than a generic message; what
    went wrong is only here. Secrets of the payload are left out (see
    errorlog.redact).
    """

    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    method = models.CharField(max_length=10)
    # The path as called, without the query; secrets in it are masked.
    endpoint = models.CharField(max_length=2000)
    # The query string and body, secrets masked.
    payload = models.JSONField(null=True, blank=True)
    error_type = models.CharField(max_length=255)
    message = models.TextField(blank=True)
    error_stack = models.TextField(blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # The name at the time, which stays when the user is deleted.
    user_repr = models.CharField(max_length=255, blank=True)
    # Set once, when a staff member marks the error as read.
    read_at = models.DateTimeField(null=True, blank=True)
    read_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    read_by_repr = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-id"]
        permissions = [
            ("manage_tasks", "Can see and run the background jobs"),
        ]

    def __str__(self) -> str:
        return f"{self.occurred_at:%Y-%m-%d %H:%M} {self.method} {self.endpoint}"
