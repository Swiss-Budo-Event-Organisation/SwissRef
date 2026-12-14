from django.apps import AppConfig


class CompetitionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "competition"

    def ready(self) -> None:
        """Load the signals and register the models with the audit log."""
        import competition.signals  # noqa: F401
        from competition import auditing

        auditing.register()

        return super().ready()
