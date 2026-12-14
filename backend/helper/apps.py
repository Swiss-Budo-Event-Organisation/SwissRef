from django.apps import AppConfig


class HelperConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "helper"

    def ready(self) -> None:
        """Register the models with the audit log."""
        from helper import auditing

        auditing.register()
        return super().ready()
