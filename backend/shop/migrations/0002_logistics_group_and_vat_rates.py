"""
The group of the logisticians, who keep the shop's catalogue, and the VAT
rates of Switzerland to start with. Both can be changed in the Django admin;
who is in the group is chosen by hand.
"""

from decimal import Decimal

from django.contrib.auth.management import create_permissions
from django.db import migrations
from django.db.models import Q

GROUP = "Shop logistics"
PERMISSIONS = [
    f"{action}_{model}"
    for model in ("category", "item", "variant")
    for action in ("add", "change", "delete", "view")
] + ["view_vatrate"]
VAT_RATES = [
    ("No VAT", Decimal("0")),
    ("Reduced rate", Decimal("2.6")),
    ("Accommodation", Decimal("3.8")),
    ("Normal rate", Decimal("8.1")),
]


def create(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config("shop")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    query = Q(content_type__app_label="shop", codename__in=PERMISSIONS)
    group, _ = Group.objects.using(db_alias).get_or_create(name=GROUP)
    group.permissions.add(*Permission.objects.using(db_alias).filter(query))

    VatRate = apps.get_model("shop", "VatRate")
    for name, rate in VAT_RATES:
        VatRate.objects.using(db_alias).get_or_create(
            name=name, defaults={"rate": rate}
        )


def remove(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    # The group stays, empty: deleting it would reach into other apps' tables.
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.clear()
        group.user_set.clear()


class Migration(migrations.Migration):
    dependencies = [("shop", "0001_catalogue")]

    operations = [migrations.RunPython(create, remove)]
