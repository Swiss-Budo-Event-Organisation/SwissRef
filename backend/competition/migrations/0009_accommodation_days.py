"""
The times an accommodation is available become days: referees ask for days
of arrival and departure, so the earliest check-in and latest check-out are
compared with those days.
"""

from datetime import datetime
from datetime import time

from django.db import migrations
from django.db import models
from django.utils import timezone


def to_days(apps, schema_editor):
    Accommodation = apps.get_model("competition", "Accommodation")
    for accommodation in Accommodation.objects.all():
        for field in ("start", "end"):
            value = getattr(accommodation, field)
            if value is not None:
                if timezone.is_aware(value):
                    value = timezone.localtime(value)
                setattr(accommodation, f"{field}_day", value.date())
        accommodation.save(update_fields=["start_day", "end_day"])


def to_times(apps, schema_editor):
    Accommodation = apps.get_model("competition", "Accommodation")
    for accommodation in Accommodation.objects.all():
        for field in ("start", "end"):
            day = getattr(accommodation, f"{field}_day")
            if day is not None:
                moment = timezone.make_aware(datetime.combine(day, time(12)))
                setattr(accommodation, field, moment)
        accommodation.save(update_fields=["start", "end"])


class Migration(migrations.Migration):
    dependencies = [
        ("competition", "0008_accommodation_request"),
    ]

    operations = [
        migrations.AddField(
            model_name="accommodation",
            name="start_day",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="accommodation",
            name="end_day",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.RunPython(to_days, to_times),
        migrations.RemoveField(model_name="accommodation", name="start"),
        migrations.RemoveField(model_name="accommodation", name="end"),
        migrations.RenameField(
            model_name="accommodation", old_name="start_day", new_name="start"
        ),
        migrations.RenameField(
            model_name="accommodation", old_name="end_day", new_name="end"
        ),
        migrations.AlterField(
            model_name="accommodation",
            name="start",
            field=models.DateField(
                blank=True, null=True, verbose_name="Earliest check-in"
            ),
        ),
        migrations.AlterField(
            model_name="accommodation",
            name="end",
            field=models.DateField(
                blank=True, null=True, verbose_name="Latest check-out"
            ),
        ),
    ]
