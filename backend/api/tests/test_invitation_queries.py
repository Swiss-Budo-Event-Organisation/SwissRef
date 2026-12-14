"""
Marking an invitation as sent takes the same number of queries however many
referees it invites: the count for a few referees is the count for many.
"""

from datetime import timedelta
from itertools import count

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from audit.models import LogEntry
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import CompetitionCategory
from competition.models import InvitedReferee
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

Role = InvitedReferee.Role
Status = Application.Status


class TestMarkSentQueries(APITestCase):
    def setUp(self):
        self.invitor = make_user("invitor", email="invitor@example.ch")
        self.client.force_authenticate(self.invitor)
        self.observers = CompetitionCategory.objects.get(name="National").observers
        self.users = count(1)
        self.events = count(1)

    def new_referee(self):
        n = next(self.users)
        return make_user(
            f"user{n}",
            first_name=f"First {n}",
            last_name=f"Last {n}",
            email=f"user{n}@example.ch",
        )

    def competition_with(self, applicants, declined, walk_ins):
        """Make a competition with applications, and the payload inviting some.

        The invited applicants include the head referee, an observer and one in
        a travel group. Some of them asked for accommodation after applying.

        Args:
            applicants: The number of applicants to invite.
            declined: The number of applicants who are left out.
            walk_ins: The number of referees to invite who did not apply.

        Returns:
            The competition and the payload.
        """
        index = next(self.events)
        start = make_event("Base").start + timedelta(days=index)
        event = make_event(f"Event {index}", start=start)
        competition = make_competition(event, self.invitor.referee, start=start)
        entries = []
        for position in range(applicants + declined):
            user = self.new_referee()
            Application.objects.create(user=user.referee, competition=competition)
            if position >= applicants:
                continue
            entry = {"referee": user.referee.pk}
            if position == 0:
                entry["role"] = Role.HEAD_REFEREE
            elif position == 1:
                user.groups.add(self.observers)
                entry["role"] = Role.OBSERVER
            elif position == 2:
                entry["travel_group"] = 1
            if position > 2:
                AccommodationRequest.objects.create(event=event, referee=user.referee)
            entries.append(entry)
        for _ in range(walk_ins):
            referee = self.new_referee().referee
            AccommodationRequest.objects.create(event=event, referee=referee)
            entries.append({"referee": referee.pk})
        return competition, {
            "referees": entries,
            "subject": "Invitation",
            "message": "See you on the mat.",
            "copy_emails": ["copy@example.ch"],
            "travel_groups": 1,
        }

    def mark_sent(self, competition, data):
        url = reverse("competition-invitation-mark-sent", args=[competition.pk])
        with self.captureOnCommitCallbacks(execute=True):
            with CaptureQueriesContext(connection) as queries:
                response = self.client.post(url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return len(queries)

    def test_the_queries_do_not_depend_on_the_number_of_referees(self):
        # The first request fills the permission cache of the user.
        self.mark_sent(*self.competition_with(3, 1, 1))
        few = self.mark_sent(*self.competition_with(5, 2, 2))
        competition, data = self.competition_with(15, 9, 8)

        many = self.mark_sent(competition, data)

        self.assertEqual(many, few)
        self.assertLessEqual(many, 100)
        statuses = Application.objects.filter(competition=competition)
        self.assertEqual(statuses.filter(status=Status.INVITED).count(), 23)
        self.assertEqual(statuses.filter(status=Status.DECLINED).count(), 9)
        # Every application's last entry in the audit log is its new status.
        for application in statuses:
            last = LogEntry.objects.filter(
                target_type__model="application", target_id=str(application.pk)
            ).first()
            change = next(c for c in last.changes if c["field"] == "status")
            self.assertEqual(change["new"], application.status)
