"""
The group of the commission and the permissions it needs, so that staff
members no longer act in every category merely by being staff: they are added
to the group and keep every right they had.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations
from django.db.models import Q

GROUP = "Commission"
PERMISSIONS = [
    *[
        ("competition", f"{action}_{model}")
        for model in ("event", "competition")
        for action in ("add", "change", "delete", "view")
    ],
    *[("helper", f"{action}_address") for action in ("add", "change", "delete")],
    ("competition", "manage_all_categories"),
    ("competition", "invite_any_competition"),
    ("competition", "grade_all_events"),
    ("competition", "edit_locked_records"),
    ("competition", "purge_application"),
]


def create(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    for label in ("competition", "helper"):
        app_config = apps.get_app_config(label)
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
        app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    User = apps.get_model("auth", "User")
    query = Q(pk__in=[])
    for app_label, codename in PERMISSIONS:
        query |= Q(content_type__app_label=app_label, codename=codename)
    group, _ = Group.objects.using(db_alias).get_or_create(name=GROUP)
    group.permissions.add(*Permission.objects.using(db_alias).filter(query))
    group.user_set.add(*User.objects.using(db_alias).filter(is_staff=True))


def remove(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    # The group stays, empty: deleting it would reach into other apps' tables.
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.clear()
        group.user_set.clear()


class Migration(migrations.Migration):
    dependencies = [
        ("competition", "0012_apply_permission"),
        ("helper", "0001_initial"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="competitioncategory",
            options={
                "permissions": [("manage_all_categories", "Can act in all categories")],
                "verbose_name": "Competition category",
                "verbose_name_plural": "Competition categories",
            },
        ),
        migrations.AlterModelOptions(
            name="invitation",
            options={
                "ordering": ["created", "sent"],
                "permissions": [
                    ("invite_any_competition", "Can invite for any competition")
                ],
            },
        ),
        migrations.AlterModelOptions(
            name="grade",
            options={
                "ordering": ["-event__start", "referee__user__last_name"],
                "permissions": [
                    (
                        "grade_all_events",
                        "Can grade and confirm attendance at any event",
                    ),
                    (
                        "edit_locked_records",
                        "Can change grades and exams after the edit window",
                    ),
                ],
                "verbose_name": "Grade",
                "verbose_name_plural": "Grades",
            },
        ),
        migrations.AlterModelOptions(
            name="application",
            options={
                "permissions": [
                    ("apply_competition", "Can apply for competitions"),
                    (
                        "purge_application",
                        "Can delete applications from the database",
                    ),
                ],
                "verbose_name": "Application",
                "verbose_name_plural": "Applications",
            },
        ),
        migrations.RunPython(create, remove),
    ]
