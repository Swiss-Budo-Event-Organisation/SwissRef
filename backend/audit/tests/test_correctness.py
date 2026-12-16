"""
The log records real changes only, with few queries, and together with them.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from celery import shared_task
from django.test import TestCase
from django.test import TransactionTestCase

from audit.models import LogEntry
from competition.models import Event
from competition.models import Grade
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from referee.models import Referee


class SameMomentTests(TestCase):
    def test_the_same_moment_in_another_zone_is_no_change(self):
        event = make_event("Open")
        before = LogEntry.objects.count()
        event = Event.objects.get(pk=event.pk)
        zurich = ZoneInfo("Europe/Zurich")
        event.start = event.start.astimezone(zurich)
        event.save()
        self.assertEqual(LogEntry.objects.count(), before)

    def test_a_later_moment_is_a_change(self):
        event = make_event("Open")
        event.start = event.start + timedelta(hours=1)
        event.save()
        entry = LogEntry.objects.filter(action="updated").latest("id")
        self.assertEqual([c["field"] for c in entry.changes], ["start"])
        self.assertTrue(entry.changes[0]["new"].endswith("+00:00"))

    def test_naive_values_stay_as_they_are(self):
        from audit.values import plain

        self.assertEqual(plain(datetime(2027, 1, 1, 8)), "2027-01-01T08:00:00")
        self.assertEqual(
            plain(datetime(2027, 1, 1, 9, tzinfo=ZoneInfo("Europe/Zurich"))),
            plain(datetime(2027, 1, 1, 8, tzinfo=UTC)),
        )


class ForeignKeyNameTests(TestCase):
    def setUp(self):
        self.event = make_event("Open")
        self.anna = make_user("anna").referee
        self.bea = make_user("bea").referee
        self.grade = Grade.objects.create(event=self.event, referee=self.anna)

    def fresh(self):
        return Grade.objects.get(pk=self.grade.pk)

    def test_names_of_unchanged_foreign_keys_are_not_looked_up(self):
        grade = self.fresh()
        grade.admin_note = "Solid"
        with mock.patch("audit.values._repr_of") as names:
            grade.save()
        names.assert_not_called()
        entry = LogEntry.objects.filter(action="updated").latest("id")
        self.assertEqual([c["field"] for c in entry.changes], ["admin_note"])

    def test_a_changed_foreign_key_names_old_and_new(self):
        grade = self.fresh()
        grade.referee = self.bea
        grade.save()
        entry = LogEntry.objects.filter(action="updated").latest("id")
        (change,) = entry.changes
        self.assertEqual(change["old"]["pk"], self.anna.pk)
        self.assertEqual(change["new"]["pk"], self.bea.pk)
        self.assertEqual(
            change["old"]["repr"], str(Referee.objects.get(pk=self.anna.pk))
        )
        self.assertIsNotNone(change["new"]["repr"])
        self.assertNotIn("lazy", change["old"])


@shared_task
def rename_event(pk: int) -> None:
    event = Event.objects.get(pk=pk)
    event.name = "Renamed"
    event.save()


class TaskTransactionTests(TransactionTestCase):
    # Keeps the data the migrations create for later tests.
    serialized_rollback = True

    def test_a_task_whose_entry_fails_leaves_the_change_undone(self):
        event = make_event("Open")
        with mock.patch.object(LogEntry, "save", side_effect=RuntimeError("no log")):
            with self.assertRaises(RuntimeError):
                rename_event.delay(event.pk)
        self.assertEqual(Event.objects.get(pk=event.pk).name, "Open")

    def test_a_task_logs_its_change_with_the_task_source(self):
        event = make_event("Open")
        rename_event.delay(event.pk)
        entry = LogEntry.objects.get(action="updated", target_id=str(event.pk))
        self.assertEqual(entry.source, "task")


class BulkDeleteTests(TestCase):
    def setUp(self):
        from competition.invitations import save_invitation
        from competition.models import InvitedReferee
        from ref_sys.tests.factories import make_competition

        self.invitor = make_user("invitor").referee
        self.anna = make_user("anna").referee
        self.bea = make_user("bea").referee
        competition = make_competition(make_event("Open"), self.invitor)
        save_invitation(competition, [self.anna, self.bea], "Invitation")
        self.rows = InvitedReferee.objects.all()

    def test_one_entry_for_each_deleted_object(self):
        import audit

        before = (
            LogEntry.objects.order_by("-id").values_list("id", flat=True).first() or 0
        )
        with audit.scope(source="system"):
            count = audit.bulk_delete(self.rows)

        self.assertEqual(count, 2)
        self.assertFalse(self.rows.exists())
        entries = LogEntry.objects.filter(id__gt=before)
        self.assertEqual(
            [(e.target_type.model, e.action) for e in entries],
            [("invitedreferee", "deleted")] * 2,
        )
        self.assertEqual(len({e.batch_id for e in entries}), 1)
        self.assertEqual(entries[0].related_type.model, "competition")

    def test_deleting_nothing_logs_nothing(self):
        import audit

        before = LogEntry.objects.count()
        self.assertEqual(audit.bulk_delete(self.rows.none()), 0)
        self.assertEqual(LogEntry.objects.count(), before)

    def test_models_with_related_objects_are_deleted_one_by_one(self):
        import audit
        from competition.models import Invitation

        before = LogEntry.objects.count()
        audit.bulk_delete(Invitation.objects.all())

        actions = [
            (e.target_type.model, e.action)
            for e in LogEntry.objects.filter(id__gt=before)
        ]
        self.assertIn(("invitation", "deleted"), actions)
        self.assertEqual(actions.count(("invitedreferee", "deleted")), 2)
