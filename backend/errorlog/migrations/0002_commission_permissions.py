"""
The permissions to read and mark errors as read and to manage the background
jobs, granted to the commission group, as the staff members in it could before
(see audit.permissions).
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

GROUP = "Commission"
APP = "errorlog"
CODENAMES = ["view_errorlog", "change_errorlog", "manage_tasks"]


def grant(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config(APP)
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    permissions = Permission.objects.using(db_alias).filter(
        content_type__app_label=APP, codename__in=CODENAMES
    )
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.add(*permissions)


def revoke(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    permissions = Permission.objects.using(db_alias).filter(
        content_type__app_label=APP, codename__in=CODENAMES
    )
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.remove(*permissions)


class Migration(migrations.Migration):
    dependencies = [
        ("errorlog", "0001_initial"),
        ("competition", "0013_commission_group"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="errorlog",
            options={
                "ordering": ["-id"],
                "permissions": [
                    ("manage_tasks", "Can see and run the background jobs")
                ],
            },
        ),
        migrations.RunPython(grant, revoke),
    ]
