from django.apps import AppConfig


class RefereeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "referee"

    def ready(self) -> None:
        """Connect the signals and register the models with the audit log."""
        import referee.signals  # noqa: F401
        from referee import auditing

        auditing.register()

        return super().ready()
