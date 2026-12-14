"""
The lists take the same number of queries however many rows they show:
the count for one row is the count for five.
"""

from datetime import date
from datetime import timedelta
from decimal import Decimal
from itertools import count

from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Accommodation
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import CompetitionCategory
from competition.models import Grade
from competition.models import Invitation
from competition.models import InvitedReferee
from helper.models import Address
from helper.models import Location
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_location
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import Referee
from referee.models import RefereeLicense

Role = InvitedReferee.Role


class QueryCountTestCase(APITestCase):
    def setUp(self):
        self.user = make_user("john")
        self.invitor = make_user("ina").referee
        self.client.force_authenticate(self.user)
        self.numbers = count(1)

    def new_user(self, **kwargs):
        n = next(self.numbers)
        return make_user(
            f"user{n}", first_name=f"First {n}", last_name=f"Last {n}", **kwargs
        )

    @staticmethod
    def rows(response):
        data = response.data
        return data["results"] if isinstance(data, dict) else data

    def count(self, url):
        # The first request also fills the user's permission cache.
        self.client.get(url)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return len(queries), len(self.rows(response))

    def assert_constant(self, url, add_row, existing=0):
        """Check that the number of queries does not depend on the number of rows.

        One row and five take the same queries.

        Args:
            url: The list to request.
            add_row: Function that adds one row.
            existing: The number of rows the list shows without them, such as the
                licenses and categories the migrations create.
        """
        add_row()
        queries, rows = self.count(url)
        self.assertEqual(rows, existing + 1)
        for _ in range(4):
            add_row()
        with self.assertNumQueries(queries):
            response = self.client.get(url)
        self.assertEqual(len(self.rows(response)), existing + 5)


class TestEventListQueries(QueryCountTestCase):
    def add_event(self):
        event = make_event("Swiss Open")
        competition = make_competition(event, self.invitor, ["National", "Region 1"])
        Application.objects.create(user=self.user.referee, competition=competition)

    def test_events(self):
        self.assert_constant(reverse("event-list"), self.add_event)

    def test_future_events(self):
        self.assert_constant(reverse("event-list-future"), self.add_event)

    def test_events_for_staff(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        self.assert_constant(reverse("event-list"), self.add_event)

    def test_events_for_category_admin(self):
        self.user.groups.add(Group.objects.get(name="Region 1 Admin"))
        self.assert_constant(reverse("event-list"), self.add_event)

    def test_events_for_category_observer(self):
        self.user.groups.add(Group.objects.get(name="Region 1 Observer"))
        self.assert_constant(reverse("event-list"), self.add_event)

    def add_started_event(self):
        """An event that has started, with John as its head referee."""
        start = timezone.now() - timedelta(hours=1)
        event = make_event("Swiss Open", start=start, end=start + timedelta(days=1))
        competition = make_competition(event, self.invitor, start=start)
        referees = [(self.user.referee, Role.HEAD_REFEREE), self.new_user().referee]
        invitation = save_invitation(competition, referees, "Invitation")
        send_invitation(invitation, self.invitor.user, email=False)

    def test_started_events(self):
        url = reverse("event-list")
        self.assert_constant(url, self.add_started_event)
        response = self.client.get(url)
        self.assertTrue(
            all(
                c["can_confirm_attendance"]
                for e in self.rows(response)
                for c in e["competitions"]
            )
        )


class TestOwnApplicationQueries(QueryCountTestCase):
    def add_application(self):
        competition = make_competition(make_event("Swiss Open"), self.invitor)
        application = Application.objects.create(
            user=self.user.referee,
            competition=competition,
            status=Application.Status.INVITED,
        )
        invitation = Invitation.objects.create(
            competition=competition, subject="Invitation", sent=timezone.now()
        )
        InvitedReferee.objects.create(invitation=invitation, application=application)

    def test_own_applications(self):
        url = reverse("application-create-list")
        self.assert_constant(url, self.add_application)
        response = self.client.get(url)
        self.assertTrue(all(a["has_invitation"] for a in response.data["results"]))


class TestOwnExaminationQueries(QueryCountTestCase):
    def add_examination(self):
        grade = Grade.objects.create(referee=self.user.referee, grade=Decimal("4.5"))
        Examination.create(
            self.user,
            license=RefereeLicense.objects.get(name="Regional"),
            date=date(2024, 1, 1),
            grade=grade,
        )

    def test_own_examinations(self):
        self.assert_constant(reverse("examinations-user"), self.add_examination)

    def add_event_examination(self):
        """An exam graded at an event whose head referee is someone else."""
        event = make_event("Swiss Open")
        competition = make_competition(event, self.invitor)
        head = self.new_user().referee
        referees = [(head, Role.HEAD_REFEREE), self.user.referee]
        send_invitation(
            save_invitation(competition, referees, "Invitation"), email=False
        )
        grade = Grade.objects.create(
            referee=self.user.referee, event=event, grade=Decimal("4.5")
        )
        Examination.create(
            self.user,
            license=RefereeLicense.objects.get(name="Regional"),
            date=date(2024, 1, 1),
            grade=grade,
        )

    def test_own_examinations_at_events(self):
        url = reverse("examinations-user")
        self.assert_constant(url, self.add_event_examination)
        response = self.client.get(url)
        self.assertTrue(all("admin_note" not in e for e in self.rows(response)))

    def test_own_grades_at_events(self):
        self.assert_constant(reverse("grades-user"), self.add_event_examination)


class TestProfileQueries(QueryCountTestCase):
    def add_profile(self):
        user = self.new_user()
        Referee.objects.filter(user=user).update(
            address=make_location().address, share_address=True, share_phone=True
        )
        Examination.create(
            user,
            license=RefereeLicense.objects.get(name="National B"),
            date=date(2024, 1, 1),
            passed=True,
        )

    def test_profiles_for_manager(self):
        """Who may edit and delete users; test_views covers the others."""
        self.client.force_authenticate(
            grant(make_user("manager"), "change_user", "delete_user")
        )
        existing = User.objects.filter(is_active=True).count()
        self.assert_constant(reverse("profile-list"), self.add_profile, existing)

    def test_referees(self):
        existing = Referee.objects.count()
        self.assert_constant(reverse("referee-list"), self.new_user, existing)


class TestApplicationQueries(QueryCountTestCase):
    def setUp(self):
        super().setUp()
        admin = make_user("admin")
        admin.groups.add(Group.objects.get(name="Region 1 Admin"))
        self.client.force_authenticate(admin)
        self.event = make_event("Swiss Open")
        self.competition = make_competition(self.event, self.invitor, ["Region 1"])

    def add_application(self):
        Application.objects.create(
            user=self.new_user().referee, competition=self.competition
        )

    def test_event_applications(self):
        url = reverse("event-applications", args=[self.event.pk])
        self.assert_constant(url, self.add_application)

    def test_competition_applications(self):
        observer = make_user("observer")
        observer.groups.add(Group.objects.get(name="Region 1 Observer"))
        self.client.force_authenticate(observer)
        url = reverse("competition-applications", args=[self.competition.pk])
        self.assert_constant(url, self.add_application)


class TestPastEventQueries(QueryCountTestCase):
    def add_event(self):
        """A past event of two days with open attendance, John heads both."""
        start = timezone.now() - timedelta(days=2)
        event = make_event("Swiss Open", start=start, end=start + timedelta(days=1))
        for day in range(2):
            competition = make_competition(
                event,
                self.invitor,
                ["National", "Region 1"],
                start=start + timedelta(days=day),
            )
            referees = [(self.user.referee, Role.HEAD_REFEREE), self.new_user().referee]
            invitation = save_invitation(competition, referees, "Invitation")
            send_invitation(invitation, self.invitor.user, email=False)

    def test_past_events_of_head_referee(self):
        url = reverse("event-list-past")
        self.assert_constant(url, self.add_event)
        response = self.client.get(url)
        self.assertTrue(all(e["open_competitions"] for e in self.rows(response)))

    def test_past_events_for_staff(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        self.assert_constant(reverse("event-list-past"), self.add_event)


class TestOptionQueries(QueryCountTestCase):
    """The lists forms pick from, which the migrations already fill."""

    def add_category(self):
        CompetitionCategory.objects.create(
            name=f"Category {next(self.numbers)}",
            parent=CompetitionCategory.objects.get(name="National"),
        )

    def add_license(self):
        RefereeLicense.objects.create(
            name=f"License {next(self.numbers)}",
            parent=RefereeLicense.objects.get(name="Regional"),
        )

    def test_categories(self):
        existing = CompetitionCategory.objects.count()
        self.assert_constant(reverse("category-list"), self.add_category, existing)

    def test_locations(self):
        existing = Location.objects.count()
        self.assert_constant(reverse("locations-list"), make_location, existing)

    def test_licenses(self):
        existing = RefereeLicense.objects.count()
        self.assert_constant(reverse("license-list"), self.add_license, existing)


class TestAccountQueries(QueryCountTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(grant(make_user("approver"), "approve_account"))

    def add_pending(self):
        n = next(self.numbers)
        user = self.new_user(is_active=False, email=f"pending{n}@example.com")
        user.account.confirmed_email = user.email
        user.account.save()

    def add_group(self):
        Group.objects.create(name=f"Group {next(self.numbers)}")

    def test_pending_accounts(self):
        self.assert_constant(reverse("pending-list"), self.add_pending)

    def test_groups(self):
        existing = Group.objects.count()
        self.assert_constant(reverse("group-list"), self.add_group, existing)


class TestInvitationQueries(QueryCountTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.invitor.user)
        self.event = make_event("Swiss Open")
        self.competition = make_competition(self.event, self.invitor, ["Region 1"])
        self.hotel = Accommodation.objects.create(
            event=self.event,
            name="Hotel",
            address=Address.objects.create(street="Hotel Street", city="Bern"),
        )
        self.license = RefereeLicense.objects.get(name="Regional")
        self.applications = []

    @staticmethod
    def rows(response):
        return response.data["applications"]

    def add_referee(self):
        """Add an applicant with an address, a license and an accommodation
        request, and invite all applicants in the draft with a copy to each."""
        user = self.new_user(email=f"referee{next(self.numbers)}@example.com")
        referee = user.referee
        referee.address = Address.objects.create(street="Main Street", city="Bern")
        referee.save()
        Examination.objects.create(
            candidate=referee, license=self.license, date="2030-01-01"
        )
        request = AccommodationRequest.objects.create(
            event=self.event,
            referee=referee,
            accommodation=self.hotel,
            arrival=date(2030, 1, 1),
            departure=date(2030, 1, 2),
        )
        self.applications.append(
            Application.objects.create(
                user=referee,
                competition=self.competition,
                accommodation_request=request,
            )
        )
        return save_invitation(
            self.competition,
            [(a.user, Role.REFEREE) for a in self.applications],
            "Invitation",
            copy_users=[a.user.user for a in self.applications],
        )

    def test_draft(self):
        url = reverse("competition-invitation", args=[self.competition.pk])
        self.assert_constant(url, self.add_referee)
        data = self.client.get(url).data
        self.assertEqual(len(data["applications"]), 5)
        self.assertEqual(len(data["invitation"]["referees"]), 5)

    def test_sent_invitation(self):
        url = reverse("competition-invitation", args=[self.competition.pk])

        def add_and_send():
            send_invitation(self.add_referee(), self.invitor.user, email=False)

        self.assert_constant(url, add_and_send)
        # An update of the sent invitation is the draft next to it.
        self.add_referee()
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)

    def put_queries(self, referees):
        """Count the queries of saving an invitation again, where half of the
        invited referees applied and half didn't until the first save."""
        competition = make_competition(self.event, self.invitor, ["Region 1"])
        entries = []
        for i in range(referees * 2):
            referee = self.new_user().referee
            AccommodationRequest.objects.create(
                event=self.event, referee=referee, accommodation=self.hotel
            )
            if i < referees:
                Application.objects.create(user=referee, competition=competition)
            entries.append({"referee": referee.pk, "role": "referee"})
        entries[0]["role"] = "head_referee"
        url = reverse("competition-invitation", args=[competition.pk])
        body = {"subject": "S", "referees": entries}
        self.assertEqual(
            self.client.put(url, body, format="json").status_code, status.HTTP_200_OK
        )
        with CaptureQueriesContext(connection) as queries:
            response = self.client.put(url, body, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data["invitation"]["referees"]), referees * 2)
        return len(queries)

    def test_save_draft(self):
        self.assertEqual(self.put_queries(2), self.put_queries(6))


class TestEventDetailQueries(QueryCountTestCase):
    """The event takes the same queries however many days it has."""

    def setUp(self):
        super().setUp()
        self.event = make_event("Swiss Open")

    def add_competition(self):
        competition = make_competition(
            self.event, self.invitor, ["National", "Region 1"]
        )
        Application.objects.create(user=self.user.referee, competition=competition)

    def assert_detail_constant(self):
        url = reverse("event-detail", args=[self.event.pk])
        self.add_competition()
        # The first request also fills the user's permission cache.
        self.client.get(url)
        with CaptureQueriesContext(connection) as queries:
            self.client.get(url)
        for _ in range(4):
            self.add_competition()
        with self.assertNumQueries(len(queries)):
            response = self.client.get(url)
        self.assertEqual(len(response.data["competitions"]), 5)

    def test_event(self):
        self.assert_detail_constant()

    def test_event_for_staff(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        self.assert_detail_constant()

    def test_event_for_category_observer(self):
        self.user.groups.add(Group.objects.get(name="Region 1 Observer"))
        self.assert_detail_constant()
