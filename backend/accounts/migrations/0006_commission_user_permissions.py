"""
The permissions to deactivate users, reset their login security, assign them
to groups and see their full profiles, granted to the commission group, which
holds every staff member since the commission group migration: so the staff
members keep their rights.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

GROUP = "Commission"
CODENAMES = [
    "deactivate_user",
    "reset_security",
    "assign_groups",
    "view_full_profiles",
]


def grant(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config("accounts")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    permissions = Permission.objects.using(db_alias).filter(
        content_type__app_label="accounts", codename__in=CODENAMES
    )
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.add(*permissions)


def revoke(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    permissions = Permission.objects.using(db_alias).filter(
        content_type__app_label="accounts", codename__in=CODENAMES
    )
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.remove(*permissions)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0005_send_email_permission"),
        ("competition", "0013_commission_group"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="account",
            options={
                "permissions": [
                    ("approve_account", "Can approve accounts"),
                    ("send_email", "Can send e-mails to users"),
                    ("deactivate_user", "Can deactivate and reactivate users"),
                    ("reset_security", "Can reset the login security of users"),
                    ("assign_groups", "Can assign users to groups"),
                    (
                        "view_full_profiles",
                        "Can see and change the full profiles of users",
                    ),
                ],
                "verbose_name": "Account",
                "verbose_name_plural": "Accounts",
            },
        ),
        migrations.RunPython(grant, revoke),
    ]
