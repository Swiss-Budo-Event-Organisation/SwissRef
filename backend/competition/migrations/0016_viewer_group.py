"""
The viewer group of each category: a group named after it that grants no
permissions, being in it is enough to read (see competition.groups).
"""

import django.db.models.deletion
from django.db import migrations
from django.db import models


def create(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    Category = apps.get_model("competition", "CompetitionCategory")
    for category in Category.objects.using(db_alias).filter(viewers__isnull=True):
        category.viewers, _ = Group.objects.using(db_alias).get_or_create(
            name=f"{category.name} Viewer"
        )
        category.save(update_fields=["viewers"])


class Migration(migrations.Migration):
    dependencies = [
        ("competition", "0015_contestfeedback"),
    ]

    operations = [
        migrations.AddField(
            model_name="competitioncategory",
            name="viewers",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="viewed_categories",
                to="auth.group",
                verbose_name="Viewer group",
            ),
        ),
        # The groups stay when migrating back: they may have members.
        migrations.RunPython(create, migrations.RunPython.noop),
    ]
