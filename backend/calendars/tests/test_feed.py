from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone
from icalendar import Calendar

from calendars.feed import REBUILD_DELAY
from calendars.feed import build
from calendars.feed import changed
from calendars.feed import rebuild_changed
from calendars.feed import rebuild_due
from calendars.feed import render
from calendars.feed import schedule_rebuild
from calendars.models import CalendarFeed
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from competition.models import Event
from competition.models import InvitedReferee
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

Status = Application.Status


def entries(user):
    calendar = Calendar.from_ical(render(user))
    return {str(e["summary"]): e for e in calendar.walk("VEVENT")}


class FeedTestCase(TestCase):
    def setUp(self):
        self.invitor = make_user("invitor")
        self.user = make_user("anna", first_name="Anna", last_name="Arm")
        self.referee = self.user.referee

    def apply(self, name="Swiss Open", status=Status.APPLIED, start=None):
        event = make_event(name, start=start)
        competition = make_competition(event, self.invitor.referee)
        return Application.objects.create(
            user=self.referee, competition=competition, status=status
        )


class TestRender(FeedTestCase):
    def test_availability_follows_the_status(self):
        expected = {
            Status.INVITED: ("CONFIRMED", "OPAQUE", "BUSY"),
            Status.PARTICIPATED: ("CONFIRMED", "OPAQUE", "BUSY"),
            Status.NOSHOW: ("CONFIRMED", "OPAQUE", "BUSY"),
            Status.SELECTED: ("TENTATIVE", "OPAQUE", "TENTATIVE"),
            Status.APPLIED: ("TENTATIVE", "TRANSPARENT", "FREE"),
            Status.NOTSELECTED: ("TENTATIVE", "TRANSPARENT", "FREE"),
        }
        for status in expected:
            self.apply(f"Event {status.name}", status=status)
        found = entries(self.user)
        for status, (state, transparency, busy) in expected.items():
            entry = found[f"Event {status.name}"]
            self.assertEqual(
                (
                    entry["status"],
                    entry["transp"],
                    entry["x-microsoft-cdo-busystatus"],
                ),
                (state, transparency, busy),
                status.name,
            )

    def test_cancelled_and_declined_are_left_out(self):
        self.apply("Cancelled", status=Status.CANCELLED)
        self.apply("Declined", status=Status.DECLINED)
        self.apply("Applied")
        self.assertEqual(list(entries(self.user)), ["Applied"])

    def test_deleted_events_are_left_out(self):
        application = self.apply("Deleted")
        application.competition.event.mark_deleted()
        self.assertEqual(entries(self.user), {})

    def test_past_events_stay_for_14_days(self):
        now = timezone.now()
        self.apply("Recent", start=now - timedelta(days=13))
        self.apply("Old", start=now - timedelta(days=15))
        self.assertEqual(list(entries(self.user)), ["Recent"])

    def test_only_own_applications(self):
        other = make_user("ben").referee
        competition = make_competition(make_event("Other"), self.invitor.referee)
        Application.objects.create(user=other, competition=competition)
        self.assertEqual(entries(self.user), {})

    def test_entry(self):
        application = self.apply("Swiss Open")
        competition = application.competition
        entry = entries(self.user)["Swiss Open"]
        self.assertEqual(
            entry.decoded("dtstart"), competition.start.replace(microsecond=0)
        )
        self.assertEqual(
            entry.decoded("dtend"),
            (competition.start + competition.duration).replace(microsecond=0),
        )
        self.assertTrue(str(entry["location"]).startswith("Dojo, Main Street, Bern"))
        self.assertTrue(str(entry["uid"]).startswith(f"application-{application.pk}@"))
        self.assertIn(f"/events/{competition.event_id}", entry["description"])

    def test_invitation_text_and_role_in_the_description(self):
        application = self.apply("Swiss Open", status=Status.SELECTED)
        invitation = save_invitation(
            application.competition,
            [(self.referee, InvitedReferee.Role.HEAD_REFEREE)],
            subject="Invitation",
            message="Please be there at 8:00.",
        )
        send_invitation(invitation)
        description = entries(self.user)["Swiss Open"]["description"]
        self.assertIn("Role: Head referee", description)
        self.assertIn("Please be there at 8:00.", description)

    def test_in_the_users_language(self):
        self.user.account.language = "de"
        self.user.account.save()
        self.apply("Swiss Open")
        description = entries(self.user)["Swiss Open"]["description"]
        self.assertIn("Status: Angemeldet", description)


class TestChanged(FeedTestCase):
    def setUp(self):
        super().setUp()
        self.application = self.apply()
        self.feed = build(CalendarFeed.objects.create(user=self.user, enabled=True))

    def later(self, **kwargs):
        return timezone.now() + timedelta(**kwargs)

    def test_unchanged(self):
        self.assertFalse(changed(self.feed))

    def test_never_built(self):
        self.feed.built = None
        self.assertTrue(changed(self.feed))

    def test_application_changed(self):
        self.application.status = Status.SELECTED
        self.application.save()
        self.assertTrue(changed(self.feed))

    def test_competition_or_event_changed(self):
        self.application.competition.save()
        self.assertTrue(changed(self.feed))
        build(self.feed)
        Event.objects.filter(pk=self.application.competition.event_id).update(
            modified=self.later(seconds=1)
        )
        self.assertTrue(changed(self.feed))

    def test_competition_left_the_window(self):
        competition = self.application.competition
        competition.start = timezone.now() - timedelta(days=10)
        competition.save()
        build(self.feed)
        self.assertFalse(changed(self.feed, now=self.later(days=3)))
        self.assertTrue(changed(self.feed, now=self.later(days=5)))

    def test_other_users_changes(self):
        other = make_user("ben").referee
        Application.objects.create(
            user=other, competition=make_competition(make_event(), self.invitor.referee)
        )
        self.assertFalse(changed(self.feed))


class TestRebuild(FeedTestCase):
    def setUp(self):
        super().setUp()
        self.application = self.apply()
        self.feed = build(CalendarFeed.objects.create(user=self.user, enabled=True))

    def test_rebuild_changed(self):
        self.assertEqual(rebuild_changed(), 0)
        self.application.status = Status.SELECTED
        self.application.save()
        self.assertEqual(rebuild_changed(), 1)
        self.feed.refresh_from_db()
        self.assertIn("STATUS:TENTATIVE", self.feed.content)
        self.assertEqual(rebuild_changed(), 0)

    def test_disabled_feeds_are_not_rebuilt(self):
        self.feed.enabled = False
        self.feed.save()
        self.application.save()
        self.assertEqual(rebuild_changed(), 0)

    def test_stale_due_rebuilds_are_given_up(self):
        CalendarFeed.objects.update(
            rebuild_due=timezone.now() - 2 * REBUILD_DELAY - timedelta(minutes=1)
        )
        rebuild_changed()
        self.feed.refresh_from_db()
        self.assertIsNone(self.feed.rebuild_due)

    @mock.patch("calendars.tasks.rebuild_feeds.apply_async")
    def test_schedule_rebuild_is_debounced(self, apply_async):
        with self.captureOnCommitCallbacks(execute=True):
            schedule_rebuild([self.user.pk])
        apply_async.assert_called_once_with(
            ([self.feed.pk],), countdown=REBUILD_DELAY.total_seconds()
        )
        self.feed.refresh_from_db()
        self.assertIsNotNone(self.feed.rebuild_due)
        with self.captureOnCommitCallbacks(execute=True):
            schedule_rebuild([self.user.pk])
        apply_async.assert_called_once()

        self.application.status = Status.SELECTED
        self.application.save()
        self.assertEqual(rebuild_due([self.feed.pk]), 1)
        self.feed.refresh_from_db()
        self.assertIsNone(self.feed.rebuild_due)
        self.assertIn("STATUS:TENTATIVE", self.feed.content)
        # Done: the next invitation schedules a rebuild again.
        with self.captureOnCommitCallbacks(execute=True):
            schedule_rebuild([self.user.pk])
        self.assertEqual(apply_async.call_count, 2)

    @mock.patch("calendars.tasks.rebuild_feeds.apply_async")
    def test_only_enabled_feeds_are_scheduled(self, apply_async):
        self.feed.enabled = False
        self.feed.save()
        with self.captureOnCommitCallbacks(execute=True):
            schedule_rebuild([self.user.pk])
        apply_async.assert_not_called()

    @mock.patch("calendars.tasks.rebuild_feeds.apply_async")
    def test_sending_an_invitation_schedules_a_rebuild(self, apply_async):
        declined = make_user("ben")
        CalendarFeed.objects.create(user=declined, enabled=True)
        competition = self.application.competition
        Application.objects.create(user=declined.referee, competition=competition)
        bystander = make_user("cleo")
        CalendarFeed.objects.create(user=bystander, enabled=True)
        invitation = save_invitation(competition, [self.referee], subject="Invitation")
        with self.captureOnCommitCallbacks(execute=True):
            send_invitation(invitation)
        apply_async.assert_called_once()
        scheduled = apply_async.call_args.args[0][0]
        self.assertCountEqual(
            scheduled,
            CalendarFeed.objects.filter(user__in=[self.user, declined]).values_list(
                "pk", flat=True
            ),
        )
