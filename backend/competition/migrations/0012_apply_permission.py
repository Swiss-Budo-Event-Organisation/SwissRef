"""
The permission to apply for competitions (see competition.applications),
granted to the member group of every category, so that everyone who may apply
today keeps the right.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

CODENAME = "apply_competition"


def member_groups(apps, db_alias):
    Group = apps.get_model("auth", "Group")
    return Group.objects.using(db_alias).filter(member_categories__isnull=False)


def grant(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config("competition")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    permission = Permission.objects.using(db_alias).get(
        content_type__app_label="competition", codename=CODENAME
    )
    for group in member_groups(apps, db_alias).distinct():
        group.permissions.add(permission)


def revoke(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Permission = apps.get_model("auth", "Permission")
    permission = Permission.objects.using(db_alias).filter(
        content_type__app_label="competition", codename=CODENAME
    )
    for group in member_groups(apps, db_alias).distinct():
        group.permissions.remove(*permission)


class Migration(migrations.Migration):
    dependencies = [
        ("competition", "0011_index_event_and_competition_start"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="application",
            options={
                "permissions": [("apply_competition", "Can apply for competitions")],
                "verbose_name": "Application",
                "verbose_name_plural": "Applications",
            },
        ),
        migrations.RunPython(grant, revoke),
    ]
