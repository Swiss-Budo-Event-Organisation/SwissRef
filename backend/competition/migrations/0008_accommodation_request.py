"""
Accommodation requests move from the applications into their own model: one
per referee and event, which the referee's applications for the event point
to. The data of the first application with any of it is kept.
"""

import django.db.models.deletion
from django.db import migrations
from django.db import models


def move_requests(apps, schema_editor):
    Application = apps.get_model("competition", "Application")
    AccommodationRequest = apps.get_model("competition", "AccommodationRequest")
    applications = Application.objects.select_related("competition").order_by("pk")
    requests = {}
    for application in applications:
        key = (application.competition.event_id, application.user_id)
        has_data = (
            application.accommodation_id is not None
            or application.accommodation_arrival is not None
            or application.accommodation_departure is not None
            or application.accommodation_remark
        )
        if key not in requests and has_data:
            requests[key] = AccommodationRequest.objects.create(
                event_id=key[0],
                referee_id=key[1],
                accommodation_id=application.accommodation_id,
                arrival=application.accommodation_arrival,
                departure=application.accommodation_departure,
                remark=application.accommodation_remark,
            )
    for application in applications:
        key = (application.competition.event_id, application.user_id)
        if key in requests:
            application.accommodation_request = requests[key]
            application.save(update_fields=["accommodation_request"])


def restore_requests(apps, schema_editor):
    Application = apps.get_model("competition", "Application")
    for application in Application.objects.select_related("accommodation_request"):
        request = application.accommodation_request
        if request is not None:
            application.accommodation_id = request.accommodation_id
            application.accommodation_arrival = request.arrival
            application.accommodation_departure = request.departure
            application.accommodation_remark = request.remark
            application.save()


class Migration(migrations.Migration):
    dependencies = [
        ("competition", "0007_observer_grade_permissions"),
        ("referee", "0003_examination_created"),
    ]

    operations = [
        migrations.CreateModel(
            name="AccommodationRequest",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "arrival",
                    models.DateField(blank=True, null=True, verbose_name="Arrival day"),
                ),
                (
                    "departure",
                    models.DateField(
                        blank=True, null=True, verbose_name="Departure day"
                    ),
                ),
                ("remark", models.TextField(blank=True, verbose_name="Remark")),
                ("created", models.DateTimeField(auto_now_add=True)),
                ("modified", models.DateTimeField(auto_now=True)),
                (
                    "accommodation",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="requests",
                        to="competition.accommodation",
                        verbose_name="Accommodation",
                    ),
                ),
                (
                    "event",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="accommodation_requests",
                        to="competition.event",
                    ),
                ),
                (
                    "referee",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="accommodation_requests",
                        to="referee.referee",
                    ),
                ),
            ],
            options={
                "verbose_name": "Accommodation request",
                "verbose_name_plural": "Accommodation requests",
                "ordering": ["event", "referee"],
            },
        ),
        migrations.AddField(
            model_name="application",
            name="accommodation_request",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="applications",
                to="competition.accommodationrequest",
                verbose_name="Accommodation request",
            ),
        ),
        migrations.AddConstraint(
            model_name="accommodationrequest",
            constraint=models.UniqueConstraint(
                fields=("event", "referee"), name="one_accommodation_request"
            ),
        ),
        migrations.RunPython(move_requests, restore_requests),
        migrations.RemoveField(
            model_name="application",
            name="accommodation",
        ),
        migrations.RemoveField(
            model_name="application",
            name="accommodation_arrival",
        ),
        migrations.RemoveField(
            model_name="application",
            name="accommodation_departure",
        ),
        migrations.RemoveField(
            model_name="application",
            name="accommodation_remark",
        ),
    ]
