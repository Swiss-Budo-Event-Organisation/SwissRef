"""
The commission group is renamed to "System Administrators": not every member
of the commission holds the role, and not everyone who holds it is one.

The group is renamed in place, so its members and permissions stay. A group
that has the new name already is kept apart under another name: merging the
two would give its members every right of the role.
"""

from django.db import migrations

OLD = "Commission"
NEW = "System Administrators"
SET_ASIDE = f"{NEW} (previous)"


def rename(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    groups = Group.objects.using(schema_editor.connection.alias)
    if not groups.filter(name=OLD).exists():
        return
    groups.filter(name=NEW).update(name=SET_ASIDE)
    groups.filter(name=OLD).update(name=NEW)


def restore(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    groups = Group.objects.using(schema_editor.connection.alias)
    groups.filter(name=NEW).update(name=OLD)
    groups.filter(name=SET_ASIDE).update(name=NEW)


class Migration(migrations.Migration):
    # After every migration that looks the group up by its old name.
    dependencies = [
        ("accounts", "0006_commission_user_permissions"),
        ("audit", "0003_commission_views_the_log"),
        ("competition", "0013_commission_group"),
        ("errorlog", "0002_commission_permissions"),
        ("referee", "0004_view_all_examinations"),
    ]

    operations = [
        migrations.RunPython(rename, restore),
    ]
