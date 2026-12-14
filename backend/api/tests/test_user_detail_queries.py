"""The user's profile takes few queries, however many competitions the user invites."""

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status

from api.tests.test_queries import QueryCountTestCase
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event


class TestUserDetailQueries(QueryCountTestCase):
    def invite_to_new_competition(self):
        """The user invites another user to one more of their competitions."""
        competition = make_competition(make_event("Swiss Open"), self.user.referee)
        invited = self.new_user()
        invitation = save_invitation(competition, [invited.referee], "Invitation")
        send_invitation(invitation, self.user, email=False)
        self.invited = invited

    def profile_queries(self, user):
        """Count the queries of the profile, after the first request."""
        url = reverse("user", args=[user.pk])
        self.client.get(url)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return len(queries)

    def test_own_profile(self):
        self.assertLessEqual(self.profile_queries(self.user), 6)

    def test_invited_users_do_not_add_queries(self):
        """An invitor's queries do not grow with the competitions they invite."""
        self.invite_to_new_competition()
        before = self.profile_queries(self.invited)
        for _ in range(4):
            self.invite_to_new_competition()
        after = self.profile_queries(self.invited)
        self.assertEqual(before, after)
