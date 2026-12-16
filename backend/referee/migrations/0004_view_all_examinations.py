"""
The permission to see all examinations, granted to the commission group,
which holds every staff member: so the staff members keep seeing them.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

GROUP = "Commission"
CODENAME = "view_all_examinations"


def grant(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config("referee")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    permission = Permission.objects.using(db_alias).get(
        content_type__app_label="referee", codename=CODENAME
    )
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.add(permission)


def revoke(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    permissions = Permission.objects.using(db_alias).filter(
        content_type__app_label="referee", codename=CODENAME
    )
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.remove(*permissions)


class Migration(migrations.Migration):
    dependencies = [
        ("referee", "0003_examination_created"),
        ("competition", "0013_commission_group"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="examination",
            options={
                "ordering": ["-date"],
                "permissions": [("view_all_examinations", "Can see all examinations")],
                "verbose_name": "Examination",
                "verbose_name_plural": "Examinations",
            },
        ),
        migrations.RunPython(grant, revoke),
    ]
