"""
The permission to send e-mails to users (see competition.mailing), granted to
the admin and observer groups of the categories.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations
from django.db.models import Q


def groups(apps, db_alias):
    Group = apps.get_model("auth", "Group")
    return (
        Group.objects.using(db_alias)
        .filter(
            Q(administered_categories__isnull=False)
            | Q(observed_categories__isnull=False)
        )
        .distinct()
    )


def grant(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config("accounts")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    permission = Permission.objects.using(db_alias).get(
        content_type__app_label="accounts", codename="send_email"
    )
    for group in groups(apps, db_alias):
        group.permissions.add(permission)


def revoke(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Permission = apps.get_model("auth", "Permission")
    permission = Permission.objects.using(db_alias).filter(
        content_type__app_label="accounts", codename="send_email"
    )
    for group in groups(apps, db_alias):
        group.permissions.remove(*permission)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_record_existing_sessions"),
        ("competition", "0011_index_event_and_competition_start"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="account",
            options={
                "permissions": [
                    ("approve_account", "Can approve accounts"),
                    ("send_email", "Can send e-mails to users"),
                ],
                "verbose_name": "Account",
                "verbose_name_plural": "Accounts",
            },
        ),
        migrations.RunPython(grant, revoke),
    ]
