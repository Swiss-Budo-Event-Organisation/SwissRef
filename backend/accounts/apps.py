from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self) -> None:
        """Load the checks and signals and register the models with the audit log."""
        import accounts.checks
        import accounts.password_change
        import accounts.signals  # noqa: F401
        from accounts import auditing

        auditing.register()

        return super().ready()
