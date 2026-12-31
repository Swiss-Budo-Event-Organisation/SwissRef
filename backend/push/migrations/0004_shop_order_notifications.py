from django.db import migrations

ORDERS = "When a referee places an order in the shop."
FIELDS = {
    "name": "New shop order",
    "description": ORDERS,
    "permission": "shop.change_order",
}
CHANNELS = ["push", "email"]


def add_kinds(apps, schema_editor):
    Notification = apps.get_model("push", "Notification")
    for channel in CHANNELS:
        Notification.objects.update_or_create(
            key="shop_orders", channel=channel, defaults=FIELDS
        )


def remove_kinds(apps, schema_editor):
    Notification = apps.get_model("push", "Notification")
    Notification.objects.filter(key="shop_orders").delete()


class Migration(migrations.Migration):
    dependencies = [("push", "0003_expense_notifications")]

    operations = [migrations.RunPython(add_kinds, remove_kinds)]
