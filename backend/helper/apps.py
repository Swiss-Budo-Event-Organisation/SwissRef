from django.apps import AppConfig


class HelperConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "helper"

    def ready(self):
        from helper import auditing

        auditing.register()
        return super().ready()
