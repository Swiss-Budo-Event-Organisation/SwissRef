"""
The permissions to see the ranking and the ranking by event, and a group
granting each. Nobody is put into them: members are added by hand. The group
of the ranking by event grants both, as its table contains the ranking.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

GROUPS = {
    "Ranking Viewer": ["view_ranking"],
    "Detailed Ranking Viewer": ["view_ranking", "view_detailed_ranking"],
}


def create(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config("competition")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    for name, codenames in GROUPS.items():
        group, _ = Group.objects.using(db_alias).get_or_create(name=name)
        group.permissions.add(
            *Permission.objects.using(db_alias).filter(
                content_type__app_label="competition", codename__in=codenames
            )
        )


def remove(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    # The groups stay, empty: deleting them would reach into other apps' tables.
    for group in Group.objects.using(db_alias).filter(name__in=GROUPS):
        group.permissions.clear()
        group.user_set.clear()


class Migration(migrations.Migration):
    dependencies = [
        ("competition", "0016_viewer_group"),
    ]

    operations = [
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
                    ("view_ranking", "Can view the ranking"),
                    ("view_detailed_ranking", "Can view the ranking by event"),
                ],
                "verbose_name": "Grade",
                "verbose_name_plural": "Grades",
            },
        ),
        migrations.RunPython(create, remove),
    ]
