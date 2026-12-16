"""
The attendance of a competition takes the same number of queries however
many referees are on its list.
"""

from datetime import timedelta
from decimal import Decimal
from itertools import count

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from api.tests.test_queries import QueryCountTestCase
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from competition.models import Grade
from competition.models import InvitedReferee
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense

Role = InvitedReferee.Role
Status = Application.Status


class TestCompetitionAttendanceQueries(QueryCountTestCase):
    def setUp(self):
        super().setUp()
        start = timezone.now() - timedelta(hours=1)
        self.event = make_event(
            "Swiss Open", start=start, end=start + timedelta(days=1)
        )
        self.competition = make_competition(self.event, self.invitor, start=start)
        self.invited = [(self.user.referee, Role.HEAD_REFEREE)]
        self.license = RefereeLicense.objects.get(name="Regional")

    def add_referees(self):
        """Invite a referee and an exam candidate, both graded, and add a
        referee who wasn't invited, with an exam."""
        referee = self.new_user().referee
        candidate = self.new_user().referee
        self.invited += [referee, (candidate, Role.EXAM_CANDIDATE)]
        invitation = save_invitation(self.competition, self.invited, "Invitation")
        send_invitation(invitation, self.invitor.user, email=False)
        Application.objects.filter(user__in=[referee, candidate]).update(
            status=Status.PARTICIPATED
        )
        for graded in (referee, candidate):
            Grade.objects.create(
                event=self.event,
                referee=graded,
                grade=Decimal("4.5"),
                entered_by=self.invitor.user,
                admin_note="Solid",
            )
        Examination.create(
            candidate,
            license=self.license,
            date=self.event.start.date(),
            competition=self.competition,
            passed=True,
        )
        added = self.new_user().referee
        Application.objects.create(
            user=added, competition=self.competition, status=Status.PARTICIPATED
        )

    def test_attendance(self):
        url = reverse("competition-attendance", args=[self.competition.pk])
        self.add_referees()
        # The first request also fills the user's permission cache.
        self.client.get(url)
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(url)
        queries = len(captured)
        self.assertEqual(len(response.data["referees"]), 4)
        for _ in range(3):
            self.add_referees()
        with self.assertNumQueries(queries):
            response = self.client.get(url)
        self.assertEqual(len(response.data["referees"]), 13)


class TestSaveAttendanceQueries(APITestCase):
    """
    Saving the attendance and the grades looks things up once for all referees.
    Only the writes grow with their number: a change and its log entry, and the
    grades and exams removed with them, at most WRITES queries for each referee.
    """

    WRITES = 4

    def setUp(self):
        self.admin = make_superuser("root")
        self.client.force_authenticate(self.admin)
        self.numbers = count(1)

    def competition_with(self, referees):
        n = next(self.numbers)
        start = timezone.now() - timedelta(hours=2, minutes=n)
        event = make_event(f"Event {n}", start=start, end=start + timedelta(days=1))
        competition = make_competition(event, self.admin.referee, start=start)
        users = [
            make_user(f"u{n}-{i}", first_name=f"F{n}-{i}", last_name=f"L{n}-{i}")
            for i in range(referees)
        ]
        invited = [(users[0].referee, Role.HEAD_REFEREE)] + [
            u.referee for u in users[1:]
        ]
        invitation = save_invitation(competition, invited, "Invitation")
        send_invitation(invitation, self.admin, email=False)
        return competition, list(Application.objects.filter(competition=competition))

    def run_steps(self, referees):
        """The queries of each step for a competition with that many referees."""
        competition, applications = self.competition_with(referees)
        queries = []
        steps = [
            (
                "put",
                reverse("competition-attendance", args=[competition.pk]),
                {
                    "referees": [
                        {"application": a.pk, "attendance": "attended"}
                        for a in applications
                    ]
                },
            ),
            (
                "post",
                reverse("grade-list"),
                {
                    "competition": competition.pk,
                    "referees": [
                        {"application": a.pk, "grade": "4.5", "admin_note": "x"}
                        for a in applications
                    ],
                },
            ),
            (
                "post",
                reverse("grade-list"),
                {
                    "competition": competition.pk,
                    "referees": [
                        {"application": a.pk, "grade": "5.5"} for a in applications
                    ],
                },
            ),
            (
                "put",
                reverse("competition-attendance", args=[competition.pk]),
                {
                    "referees": [
                        {"application": a.pk, "attendance": "no_show"}
                        for a in applications
                    ]
                },
            ),
        ]
        for method, url, data in steps:
            with CaptureQueriesContext(connection) as captured:
                response = getattr(self.client, method)(url, data, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            queries.append(len(captured))
        return queries

    def test_only_the_writes_depend_on_the_number_of_referees(self):
        self.run_steps(2)  # fills the permission cache of the user
        few = self.run_steps(3)
        many = self.run_steps(9)
        for step, (small, big) in enumerate(zip(few, many, strict=True)):
            self.assertLessEqual(big - small, self.WRITES * 6, f"step {step}")
        # The attendance, which writes nothing per referee but the statuses.
        self.assertEqual(many[0], few[0])
