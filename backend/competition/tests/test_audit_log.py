from datetime import timedelta
from unittest.mock import patch

from django.contrib.admin.sites import site
from django.test import RequestFactory
from django.test import TestCase
from django.utils import timezone

import audit
from audit.models import LogEntry
from competition.models import CompetitionCategory
from competition.models import Event
from competition.tasks import archive_past_events
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user

Status = Event.Status


def entries(**filters):
    return LogEntry.objects.filter(**filters).order_by("id")


class EventLogTests(TestCase):
    def setUp(self):
        self.staff = make_user("staff", is_staff=True)
        self.invitor = make_user("invitor").referee

    def test_creating_and_changing_an_event(self):
        with audit.scope(actor=self.staff):
            event = make_event("Open")
            event.name = "Open 2027"
            event.save()
        created, updated = entries(target_type__model="event")
        self.assertEqual((created.action, updated.action), ("created", "updated"))
        self.assertEqual(created.actor, self.staff)
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in updated.changes],
            [("name", "Open", "Open 2027")],
        )

    def test_status_changes_are_classified(self):
        event = make_event("Open")
        for status, action in (
            (Status.ARCHIVED, "archived"),
            (Status.ACTIVE, "restored"),
            (Status.DELETED, "deleted"),
            (Status.ACTIVE, "restored"),
            (Status.HIDDEN, "updated"),
        ):
            event.status = status
            event.save()
            self.assertEqual(entries(target_type__model="event").last().action, action)

    def test_deleted_at_is_not_logged_separately(self):
        event = make_event("Open")
        event.status = Status.DELETED
        event.save()
        fields = [
            c["field"] for c in entries(target_type__model="event").last().changes
        ]
        self.assertEqual(fields, ["status"])

    def test_competition_shows_on_its_event(self):
        event = make_event("Open")
        competition = make_competition(event, self.invitor)
        entry = entries(
            target_type__model="competition", target_id=str(competition.pk)
        ).first()
        self.assertEqual(entry.action, "created")
        self.assertEqual(
            (entry.related_type.model, entry.related_id), ("event", str(event.pk))
        )
        competition.referees = 12
        competition.save()
        self.assertEqual(
            entries(target_type__model="competition").last().changes[0]["field"],
            "referees",
        )

    def test_categories_are_logged(self):
        competition = make_competition(make_event("Open"), self.invitor)
        category = CompetitionCategory.objects.create(name="Youth")
        competition.category.add(category)
        change = entries(target_type__model="competition").last().changes[0]
        self.assertEqual((change["field"], change["added"]), ("category", ["Youth"]))


class EventBulkTests(TestCase):
    def test_admin_actions_log_each_event(self):
        admin = site._registry[Event]
        request = RequestFactory().post("/admin/")
        request.user = make_superuser()
        # The request's user is the actor of the entries.
        with audit.scope(request=request):
            a, b = make_event("A"), make_event("B", slug="b")
            events = Event.objects.filter(pk__in=[a.pk, b.pk])
            admin.archive(request, events)
            admin.mark_deleted(request, Event.objects.filter(pk=a.pk))
            with patch.object(admin, "message_user"):
                admin.restore(request, Event.objects.filter(pk=a.pk))
        actions = [
            e.action
            for e in entries(target_type__model="event").exclude(action="created")
        ]
        self.assertEqual(actions, ["archived", "archived", "deleted", "restored"])
        self.assertEqual(entries(action="archived").first().actor, request.user)

    def test_archive_task_logs_as_a_task(self):
        from competition.invitations import save_invitation
        from competition.invitations import send_invitation
        from competition.models import Application
        from competition.models import InvitedReferee

        invitor = make_user("invitor").referee
        referee = make_user("ref").referee
        start = timezone.now() - timedelta(days=200)
        event = make_event("Old", start=start, end=start + timedelta(days=1))
        competition = make_competition(event, invitor, start=start)
        invitation = save_invitation(
            competition, [(referee, InvitedReferee.Role.HEAD_REFEREE)], "Invitation"
        )
        send_invitation(invitation, invitor.user, email=False)
        competition.applications.update(status=Application.Status.PARTICIPATED)

        self.assertEqual(archive_past_events.apply().get(), 1)

        entry = entries(action="archived").get()
        self.assertEqual((entry.source, entry.actor), ("task", None))
        self.assertEqual(entry.task, "competition.tasks.archive_past_events")
