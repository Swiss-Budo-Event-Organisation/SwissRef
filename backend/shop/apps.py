from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ShopConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "shop"
    verbose_name = _("Shop")

    def ready(self) -> None:
        """Register the models with the audit log."""
        from shop import auditing

        auditing.register()

        return super().ready()
