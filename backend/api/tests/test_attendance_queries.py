"""
The attendance of a competition takes the same number of queries however
many referees are on its list.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from api.tests.test_queries import QueryCountTestCase
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from competition.models import Grade
from competition.models import InvitedReferee
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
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
