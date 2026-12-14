from django.apps import AppConfig


class AuditConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "audit"

    def ready(self) -> None:
        """Connect the signals of the audit log and of Celery tasks."""
        from audit import signals

        signals.connect()
        from audit import tasks

        tasks.connect()
        return super().ready()
