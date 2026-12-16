"""
The commission group may open the audit log, as the staff members in it could
before (see audit.permissions).
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

GROUP = "Commission"
APP = "audit"
CODENAMES = ["view_logentry"]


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
        ("audit", "0002_immutable_trigger"),
        ("competition", "0013_commission_group"),
    ]

    operations = [
        migrations.RunPython(grant, revoke),
    ]
