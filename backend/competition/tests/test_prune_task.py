"""
Deleted events, grades and exams are deleted for good a year after they
were deleted (#74).
"""

from datetime import date
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Accommodation
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import Competition
from competition.models import Event
from competition.models import Grade
from competition.models import Invitation
from competition.tasks import PRUNE_AFTER_DAYS
from competition.tasks import prune_deleted
from helper.models import Address
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense


def deleted_ago(entry, days):
    """Pretend the entry was deleted `days` days ago."""
    type(entry)._base_manager.filter(pk=entry.pk).update(
        deleted_at=timezone.now() - timedelta(days=days)
    )


class TestPruneDeleted(TestCase):
    def setUp(self):
        self.invitor = make_user("invitor").referee
        self.anna = make_user("anna").referee
        self.regional = RefereeLicense.objects.get(name="Regional")

    def full_event(self, name):
        """An event with an accommodation, an application, an invitation,
        a grade and an exam taken at it."""
        event = make_event(name)
        competition = make_competition(event, self.invitor)
        accommodation = Accommodation.objects.create(
            event=event,
            name="Hotel",
            address=Address.objects.create(street=f"{name} Street", city="Bern"),
        )
        request = AccommodationRequest.objects.create(
            event=event, referee=self.anna, accommodation=accommodation
        )
        Application.objects.create(
            user=self.anna, competition=competition, accommodation_request=request
        )
        invitation = save_invitation(competition, [self.anna], "Invitation")
        send_invitation(invitation, self.invitor.user, email=False)
        grade = Grade.objects.create(event=event, referee=self.anna, grade=8)
        Examination.objects.create(
            candidate=self.anna,
            license=self.regional,
            date=date(2026, 5, 1),
            competition=competition,
            grade=grade,
        )
        return event

    def test_events_deleted_a_year_ago(self):
        old = self.full_event("Old")
        recent = self.full_event("Recent")
        kept = self.full_event("Kept")
        for event in (old, recent):
            event.mark_deleted()
        deleted_ago(old, PRUNE_AFTER_DAYS + 1)
        deleted_ago(recent, PRUNE_AFTER_DAYS - 1)
        address = old.accommodations.get().address

        self.assertEqual(prune_deleted()["events"], 1)

        self.assertFalse(Event.objects.filter(pk=old.pk).exists())
        self.assertEqual(set(Event.objects.all()), {recent, kept})
        self.assertFalse(Competition.objects.filter(event_id=old.pk).exists())
        self.assertFalse(Application.objects.filter(competition__event_id=old.pk))
        self.assertFalse(Invitation.objects.filter(competition__event_id=old.pk))
        self.assertFalse(Grade.all_objects.filter(event_id=old.pk).exists())
        self.assertFalse(Address.objects.filter(pk=address.pk).exists())
        # The exam is the referee's: it stays, without the competition.
        self.assertEqual(Examination.objects.filter(competition=None).count(), 1)
        self.assertEqual(Examination.objects.count(), 3)

    def test_events_not_deleted_stay(self):
        event = self.full_event("Archived")
        event.archive()
        Event.objects.filter(pk=event.pk).update(
            modified=timezone.now() - timedelta(days=800)
        )
        self.assertEqual(prune_deleted()["events"], 0)
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())

    def test_grades_and_exams_deleted_a_year_ago(self):
        event = make_event()
        old_grade = Grade.objects.create(event=event, referee=self.anna, grade=7)
        recent_grade = Grade.objects.create(event=None, referee=self.anna, grade=6)
        Grade.objects.create(event=None, referee=self.anna, grade=5)
        address = Address.objects.create(street="Exam Street", city="Bern")
        old_exam = Examination.objects.create(
            candidate=self.anna,
            license=self.regional,
            date=date(2025, 1, 1),
            address=address,
        )
        kept_exam = Examination.objects.create(
            candidate=self.anna, license=self.regional, date=date(2025, 2, 1)
        )
        for entry, days in (
            (old_grade, PRUNE_AFTER_DAYS + 1),
            (recent_grade, PRUNE_AFTER_DAYS - 1),
            (old_exam, PRUNE_AFTER_DAYS),
        ):
            entry.soft_delete()
            deleted_ago(entry, days)

        self.assertEqual(
            prune_deleted(), {"exams": 1, "grades": 1, "feedback": 0, "events": 0}
        )

        self.assertFalse(Grade.all_objects.filter(pk=old_grade.pk).exists())
        self.assertTrue(Grade.all_objects.filter(pk=recent_grade.pk).exists())
        self.assertEqual(Grade.all_objects.count(), 2)
        self.assertEqual(list(Examination.all_objects.all()), [kept_exam])
        self.assertFalse(Address.objects.filter(pk=address.pk).exists())
