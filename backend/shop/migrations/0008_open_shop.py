from django.conf import settings
from django.contrib.auth.management import create_permissions
from django.db import migrations
from django.db.models import Q

GROUP = "Shop customers"
# Seeing what is offered and where to collect it, ordering, and one's orders.
PERMISSIONS = [
    "view_item",
    "view_category",
    "view_collectionpoint",
    "add_order",
    "view_order",
]


def open_shop(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config("shop")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    query = Q(content_type__app_label="shop", codename__in=PERMISSIONS)
    group, _ = Group.objects.using(db_alias).get_or_create(name=GROUP)
    group.permissions.add(*Permission.objects.using(db_alias).filter(query))
    group.user_set.add(*User.objects.using(db_alias).values_list("pk", flat=True))


def close_shop(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    # The group stays, empty: deleting it would reach into other apps' tables.
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.clear()
        group.user_set.clear()


class Migration(migrations.Migration):
    dependencies = [
        ("shop", "0007_invoicing"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [migrations.RunPython(open_shop, close_shop)]
