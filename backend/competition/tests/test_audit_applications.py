from django.test import TestCase

import audit
from accounts import deletion
from audit.models import LogEntry
from competition.models import Accommodation
from competition.models import AccommodationRequest
from competition.models import Application
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_location
from ref_sys.tests.factories import make_user

Status = Application.Status


def entries(**filters):
    return LogEntry.objects.filter(**filters).order_by("id")


class ApplicationLogTests(TestCase):
    def setUp(self):
        self.invitor = make_user("invitor").referee
        self.user = make_user("anna", first_name="Anna")
        self.event = make_event("Open")
        self.competition = make_competition(self.event, self.invitor)

    def test_application_shows_on_the_competition(self):
        with audit.scope(actor=self.user):
            application = Application.objects.create(
                user=self.user.referee, competition=self.competition
            )
            application.status = Status.CANCELLED
            application.save(update_fields=["status", "modified"])
        created, updated = entries(target_type__model="application")
        self.assertEqual((created.action, updated.action), ("created", "updated"))
        self.assertEqual(created.related_type.model, "competition")
        self.assertEqual(created.related_id, str(self.competition.pk))
        self.assertEqual(updated.actor, self.user)
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in updated.changes],
            [("status", Status.APPLIED, Status.CANCELLED)],
        )

    def test_linking_the_accommodation_request_logs_each_application(self):
        hotel = Accommodation.objects.create(
            event=self.event, name="Hotel", address=make_location().address
        )
        application = Application.objects.create(
            user=self.user.referee, competition=self.competition
        )
        request = AccommodationRequest.objects.create(
            event=self.event, referee=self.user.referee, accommodation=hotel
        )
        audit.bulk_update(
            Application.objects.filter(pk=application.pk),
            accommodation_request=request,
        )
        entry = entries(target_type__model="application", action="updated").get()
        self.assertEqual([c["field"] for c in entry.changes], ["accommodation_request"])

    def test_anonymising_removes_the_log_of_the_applications(self):
        staff = make_user("staff", is_staff=True)
        with audit.scope(actor=staff):
            application = Application.objects.create(
                user=self.user.referee, competition=self.competition
            )
        deletion.delete_account(self.user, by=staff, notify=False)
        deletion.anonymise(self.user)
        self.assertFalse(entries(target_type__model="application").exists())
        dump = " ".join(e.target_repr for e in LogEntry.objects.all())
        self.assertNotIn("Anna", dump)
        # The application itself stays.
        self.assertTrue(Application.objects.filter(pk=application.pk).exists())


class AccommodationOfferLogTests(TestCase):
    def test_offer_shows_on_the_event(self):
        event = make_event("Open")
        hotel = Accommodation.objects.create(
            event=event, name="Hotel", address=make_location().address
        )
        hotel.name = "Hotel Bern"
        hotel.save()
        rows = entries(target_type__model="accommodation")
        self.assertEqual([e.action for e in rows], ["created", "updated"])
        self.assertEqual(rows[0].related_type.model, "event")
        self.assertEqual(rows[0].related_id, str(event.pk))
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in rows[1].changes],
            [("name", "Hotel", "Hotel Bern")],
        )
