"""
Default data: the referee licenses, the competition categories with their
member, admin and observer groups, and the examiner groups.
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

from competition.groups import admin_codenames
from competition.groups import group_names
from competition.groups import observer_codenames
from competition.groups import permissions_query

# Referee licenses, highest first. Each license's parent is the next higher
# license in this list.
LICENSES = [
    "IJF Intercontinental",
    "IJF Continental",
    "National A",
    "National B",
    "Regional",
]

CATEGORIES = [
    "International",
    "National",
    "Region 1",
    "Region 2",
    "Region 3",
    "Adapted Judo",
]

# Examiner groups and the licenses they may record examinations for.
EXAMINERS = {
    "Examiner International": ["IJF Intercontinental", "IJF Continental"],
    "Examiner National": ["National A", "National B"],
    "Examiner Regional": ["Regional"],
}
EXAMINER_PERMISSIONS = [
    ("referee", "add_examination"),
    ("referee", "view_examination"),
]

# The admins of this category may also add and change licenses.
LICENSE_ADMIN_CATEGORY = "National"
LICENSE_ADMIN_PERMISSIONS = [
    ("referee", "add_refereelicense"),
    ("referee", "change_refereelicense"),
]


def create_default_data(apps, schema_editor):
    db_alias = schema_editor.connection.alias

    # Permissions are normally created after all migrations ran (post_migrate);
    # create them now so that they can be assigned.
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
        app_config.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    CompetitionCategory = apps.get_model("competition", "CompetitionCategory")
    RefereeLicense = apps.get_model("referee", "RefereeLicense")
    groups = Group.objects.using(db_alias)

    def permissions(codenames):
        return Permission.objects.using(db_alias).filter(permissions_query(codenames))

    licenses = {}
    parent = None
    for name in LICENSES:
        parent = RefereeLicense.objects.using(db_alias).create(name=name, parent=parent)
        licenses[name] = parent

    admin_permissions = list(permissions(admin_codenames()))
    observer_permissions = list(permissions(observer_codenames()))
    for name in CATEGORIES:
        member_name, admin_name, observer_name, _ = group_names(name)
        admins = groups.create(name=admin_name)
        admins.permissions.add(*admin_permissions)
        observers = groups.create(name=observer_name)
        observers.permissions.add(*observer_permissions)
        CompetitionCategory.objects.using(db_alias).create(
            name=name,
            members=groups.create(name=member_name),
            admins=admins,
            observers=observers,
        )
        if name == LICENSE_ADMIN_CATEGORY:
            admins.permissions.add(*permissions(LICENSE_ADMIN_PERMISSIONS))

    examiner_permissions = list(permissions(EXAMINER_PERMISSIONS))
    for group_name, license_names in EXAMINERS.items():
        group = groups.create(name=group_name)
        group.permissions.add(*examiner_permissions)
        for license_name in license_names:
            licenses[license_name].examiners = group
            licenses[license_name].save(update_fields=["examiners"])


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("competition", "0002_initial"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("helper", "0001_initial"),
        ("referee", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_default_data, migrations.RunPython.noop),
    ]
