from django.db import migrations


def remove_feeds(apps, schema_editor):
    """Remove the feeds of accounts that are deleted or anonymised already."""
    CalendarFeed = apps.get_model("calendars", "CalendarFeed")
    CalendarFeed.objects.filter(user__account__deleted=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0003_account_deleted"),
        ("calendars", "0001_initial"),
    ]

    operations = [migrations.RunPython(remove_feeds, migrations.RunPython.noop)]
