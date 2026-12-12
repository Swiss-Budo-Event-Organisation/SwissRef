"""
The earliest check-in and latest check-out of an accommodation are times
again; only the requests ask for days. A day becomes the start of that day
for the check-in and its last minute for the check-out, so the accommodation
stays available on the same days.
"""

from datetime import datetime
from datetime import time

from django.db import migrations
from django.db import models
from django.utils import timezone

TIMES = {"start": time(0, 0), "end": time(23, 59)}


def to_times(apps, schema_editor):
    Accommodation = apps.get_model("competition", "Accommodation")
    for accommodation in Accommodation.objects.all():
        for field, at in TIMES.items():
            day = getattr(accommodation, field)
            if day is not None:
                moment = timezone.make_aware(datetime.combine(day, at))
                setattr(accommodation, f"{field}_time", moment)
        accommodation.save(update_fields=["start_time", "end_time"])


def to_days(apps, schema_editor):
    Accommodation = apps.get_model("competition", "Accommodation")
    for accommodation in Accommodation.objects.all():
        for field in TIMES:
            moment = getattr(accommodation, f"{field}_time")
            if moment is not None:
                setattr(accommodation, field, timezone.localdate(moment))
        accommodation.save(update_fields=list(TIMES))


class Migration(migrations.Migration):
    dependencies = [
        ("competition", "0009_accommodation_days"),
    ]

    operations = [
        migrations.AddField(
            model_name="accommodation",
            name="start_time",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="accommodation",
            name="end_time",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(to_times, to_days),
        migrations.RemoveField(model_name="accommodation", name="start"),
        migrations.RemoveField(model_name="accommodation", name="end"),
        migrations.RenameField(
            model_name="accommodation", old_name="start_time", new_name="start"
        ),
        migrations.RenameField(
            model_name="accommodation", old_name="end_time", new_name="end"
        ),
        migrations.AlterField(
            model_name="accommodation",
            name="start",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="Earliest check-in"
            ),
        ),
        migrations.AlterField(
            model_name="accommodation",
            name="end",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="Latest check-out"
            ),
        ),
    ]
