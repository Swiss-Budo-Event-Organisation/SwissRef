from django.db import migrations

CONFIRM = "When the head referee asks the user to confirm their expenses of an event."
REVIEW = (
    "When a referee changed their expenses of an event the user is head referee "
    "or invitor of, and the change awaits confirmation."
)

KINDS = [
    {"key": "expenses", "name": "Expenses to confirm", "description": CONFIRM},
    {"key": "expenses_review", "name": "Expenses changed", "description": REVIEW},
    {
        "key": "expenses",
        "channel": "email",
        "name": "Expenses to confirm",
        "description": CONFIRM,
    },
    {
        "key": "expenses_review",
        "channel": "email",
        "name": "Expenses changed",
        "description": REVIEW,
    },
]


def add_kinds(apps, schema_editor):
    Notification = apps.get_model("push", "Notification")
    for kind in KINDS:
        fields = {"channel": "push", **kind}
        Notification.objects.update_or_create(
            key=fields.pop("key"), channel=fields.pop("channel"), defaults=fields
        )


def remove_kinds(apps, schema_editor):
    Notification = apps.get_model("push", "Notification")
    Notification.objects.filter(key__in=["expenses", "expenses_review"]).delete()


class Migration(migrations.Migration):
    dependencies = [("push", "0002_notification")]

    operations = [migrations.RunPython(add_kinds, remove_kinds)]
