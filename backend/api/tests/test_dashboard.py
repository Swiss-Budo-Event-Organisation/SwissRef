from datetime import date
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.dashboard import next_birthday
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from competition.models import Event
from competition.models import InvitedReferee
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

Status = Application.Status
Role = InvitedReferee.Role
URL = reverse("dashboard")


class DashboardTestCase(APITestCase):
    def setUp(self):
        self.now = timezone.now()
        self.invitor = make_user("invitor", first_name="Ivo", last_name="Invitor")
        self.anna = make_user("anna", first_name="Anna", last_name="Ref")

    def get(self, user):
        self.client.force_authenticate(user)
        response = self.client.get(URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data

    def apply(self, competition, user, application_status=Status.APPLIED):
        return Application.objects.create(
            competition=competition, user=user.referee, status=application_status
        )

    def test_requires_authentication(self):
        self.assertEqual(self.client.get(URL).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_empty(self):
        data = self.get(self.anna)
        self.assertEqual(data["invitations"], [])
        self.assertIsNone(data["last_participation"])
        self.assertEqual(
            data["actions"],
            {
                "open_attendance": [],
                "invitations_to_send": [],
                "expenses_to_confirm": [],
                "expenses_to_review": [],
                "pending_accounts": None,
            },
        )
        self.assertEqual(data["missing_referees"], [])

    def test_upcoming_invitations(self):
        later = make_event("Later", start=self.now + timedelta(days=20))
        sooner = make_event("Sooner", start=self.now + timedelta(days=5))
        past = make_event("Past", start=self.now - timedelta(days=5))
        deleted = make_event(
            "Deleted", start=self.now + timedelta(days=3), status=Event.Status.DELETED
        )
        for event in (later, sooner, past, deleted):
            self.apply(
                make_competition(event, self.invitor.referee), self.anna, Status.INVITED
            )
        applied = make_event("Applied", start=self.now + timedelta(days=4))
        self.apply(make_competition(applied, self.invitor.referee), self.anna)

        data = self.get(self.anna)

        self.assertEqual([i["name"] for i in data["invitations"]], ["Sooner", "Later"])
        self.assertEqual(data["invitations"][0]["event"], sooner.pk)
        self.assertEqual(data["invitations"][0]["location"], "Dojo")
        self.assertEqual(self.get(self.invitor)["invitations"], [])

    def test_last_participation(self):
        old = make_event("Old", start=self.now - timedelta(days=100))
        recent = make_event("Recent", start=self.now - timedelta(days=10))
        noshow = make_event("No show", start=self.now - timedelta(days=2))
        self.apply(
            make_competition(old, self.invitor.referee), self.anna, Status.PARTICIPATED
        )
        self.apply(
            make_competition(recent, self.invitor.referee),
            self.anna,
            Status.PARTICIPATED,
        )
        self.apply(
            make_competition(noshow, self.invitor.referee), self.anna, Status.NOSHOW
        )

        data = self.get(self.anna)

        self.assertEqual(data["last_participation"]["name"], "Recent")
        self.assertIsNone(self.get(self.invitor)["last_participation"])

    def test_open_attendance_of_the_head_referee(self):
        start = self.now - timedelta(days=1)
        event = make_event("Open", start=start)
        competition = make_competition(event, self.invitor.referee, start=start)
        hanna = make_user("hanna")
        invitation = save_invitation(
            competition, [(hanna.referee, Role.HEAD_REFEREE), self.anna.referee], "Hi"
        )
        send_invitation(invitation, self.invitor, email=False)

        actions = self.get(hanna)["actions"]

        self.assertEqual(
            [c["competition"] for c in actions["open_attendance"]], [competition.pk]
        )
        self.assertEqual(self.get(self.anna)["actions"]["open_attendance"], [])

    def test_invitations_to_send(self):
        closed = make_competition(
            make_event("Closed", start=self.now + timedelta(days=30)),
            self.invitor.referee,
            application_close=self.now - timedelta(hours=1),
        )
        soon = make_competition(
            make_event("Soon", start=self.now + timedelta(days=7)),
            self.invitor.referee,
        )
        # Registration still open and the competition far away: not due yet.
        make_competition(
            make_event("Open", start=self.now + timedelta(days=60)),
            self.invitor.referee,
            application_close=self.now + timedelta(days=30),
        )
        sent = make_competition(
            make_event("Sent", start=self.now + timedelta(days=5)),
            self.invitor.referee,
        )
        send_invitation(
            save_invitation(sent, [self.anna.referee], "Hi"), self.invitor, email=False
        )

        actions = self.get(self.invitor)["actions"]

        self.assertEqual(
            [c["competition"] for c in actions["invitations_to_send"]],
            [soon.pk, closed.pk],
        )
        self.assertEqual(self.get(self.anna)["actions"]["invitations_to_send"], [])

    def test_pending_accounts_for_those_who_may_see_them(self):
        make_user("newbie", is_active=False, email="newbie@example.com")
        approver = grant(make_user("approver"), "approve_account")
        self.assertEqual(self.get(approver)["actions"]["pending_accounts"], 0)
        self.assertIsNone(self.get(self.anna)["actions"]["pending_accounts"])

    def test_birthdays_of_users_who_share_them(self):
        today = timezone.localdate()

        def born(user, days, share=True):
            referee = user.referee
            referee.dob = (today + timedelta(days=days)).replace(year=1990)
            referee.share_dob = share
            referee.save()

        born(self.anna, 3)
        born(self.invitor, 0)
        born(make_user("secret", first_name="Sec"), 1, share=False)
        born(make_user("far", first_name="Far"), 20)
        hidden = make_user("hidden", first_name="Hid")
        born(hidden, 2)
        hidden.account.hidden = True
        hidden.account.save()
        inactive = make_user("gone", first_name="Gone", is_active=False)
        born(inactive, 2)

        birthdays = self.get(self.anna)["birthdays"]

        self.assertEqual([b["name"] for b in birthdays], ["Ivo Invitor", "Anna Ref"])
        self.assertEqual(birthdays[0]["date"], today)
        self.assertNotIn("dob", birthdays[0])

    def test_next_birthday(self):
        today = date(2026, 12, 8)
        self.assertEqual(next_birthday(date(1990, 12, 8), today), date(2026, 12, 8))
        self.assertEqual(next_birthday(date(1990, 1, 2), today), date(2027, 1, 2))
        self.assertEqual(next_birthday(date(2000, 2, 29), today), date(2027, 2, 28))
        self.assertEqual(
            next_birthday(date(2000, 2, 29), date(2028, 1, 1)), date(2028, 2, 29)
        )

    def test_missing_referees(self):
        short = make_competition(
            make_event("Short", start=self.now + timedelta(days=10)),
            self.invitor.referee,
            referees=3,
        )
        self.apply(short, self.anna)
        self.apply(short, self.invitor, Status.CANCELLED)
        full = make_competition(
            make_event("Full", start=self.now + timedelta(days=5)),
            self.invitor.referee,
            referees=1,
        )
        self.apply(full, self.invitor, Status.INVITED)
        # No number of referees given: nothing is missing.
        make_competition(
            make_event("Unknown", start=self.now + timedelta(days=5)),
            self.invitor.referee,
        )
        make_competition(
            make_event(
                "Hidden", start=self.now + timedelta(days=5), status=Event.Status.HIDDEN
            ),
            self.invitor.referee,
            referees=3,
        )
        past = make_event("Past", start=self.now - timedelta(days=1))
        make_competition(past, self.invitor.referee, referees=3)

        missing = self.get(self.anna)["missing_referees"]

        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["competition"], short.pk)
        self.assertEqual(missing[0]["referees"], 3)
        self.assertEqual(missing[0]["candidates"], 1)
        self.assertTrue(missing[0]["applied"])
        self.assertTrue(missing[0]["registration_open"])
        self.assertFalse(self.get(make_user("ben"))["missing_referees"][0]["applied"])

    def test_missing_referees_limited(self):
        for day in range(7):
            make_competition(
                make_event(f"Event {day}", start=self.now + timedelta(days=day + 1)),
                self.invitor.referee,
                referees=2,
            )
        missing = self.get(self.anna)["missing_referees"]
        self.assertEqual([m["name"] for m in missing], [f"Event {d}" for d in range(5)])

    def test_query_count_does_not_grow(self):
        for day in range(3):
            event = make_event(f"Event {day}", start=self.now + timedelta(days=day + 1))
            competition = make_competition(event, self.invitor.referee, referees=2)
            self.apply(competition, self.anna, Status.INVITED)
        self.client.force_authenticate(self.anna)
        with self.assertNumQueries(13):
            self.client.get(URL)
