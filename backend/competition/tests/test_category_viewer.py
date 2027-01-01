from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APITestCase

from competition.models import Accommodation
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import Event
from competition.models import Invitation
from competition.models import InvitedReferee
from helper.models import Address
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of


class ViewerTestCase(APITestCase):
    def setUp(self):
        self.invitor = make_user("invitor")
        # Two days, of which only the first is in the viewer's category.
        self.event = make_event("Open", start=timezone.now() - timedelta(days=1))
        self.day = make_competition(self.event, self.invitor.referee, ["Region 1"])
        self.other_day = make_competition(
            self.event, self.invitor.referee, ["Region 2"]
        )
        self.foreign_event = make_event("Foreign")
        self.foreign = make_competition(
            self.foreign_event, self.invitor.referee, ["Region 2"]
        )
        self.viewer = member_of("viewer", "Region 1 Viewer")
        self.nobody = member_of("nobody")
        self.referee = make_user(
            "anna", first_name="Anna", last_name="Muster", email="anna@example.com"
        ).referee
        self.application = self.apply(self.referee, self.day)

    def apply(self, referee, competition, status=Application.Status.INVITED):
        return Application.objects.create(
            user=referee, competition=competition, status=status
        )

    def invite(self, competition, application, sent=None):
        invitation = Invitation.objects.create(
            competition=competition,
            subject="Invitation",
            message="Welcome",
            sent=sent,
            copy_emails=["copy@example.com"],
        )
        InvitedReferee.objects.create(
            invitation=invitation,
            application=application,
            role=InvitedReferee.Role.HEAD_REFEREE,
        )
        return invitation

    def url(self, name, competition=None):
        return f"/api/competition/{(competition or self.day).pk}/{name}/"


class TestViewerReads(ViewerTestCase):
    def test_applications_of_the_event(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.get(f"/api/events/{self.event.pk}/applications/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([a["name"] for a in response.data], ["Anna Muster"])

    def test_draft_and_sent_invitation(self):
        self.invite(self.day, self.application, sent=timezone.now())
        self.invite(self.day, self.application)
        self.client.force_authenticate(self.viewer)

        response = self.client.get(self.url("invitation"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.data), {"read_only", "competition", "draft", "last_sent"}
        )
        for key in ("draft", "last_sent"):
            self.assertEqual(
                set(response.data[key]),
                {"subject", "message", "sent", "modified", "groups"},
            )
            self.assertEqual(
                response.data[key]["groups"][0]["referees"], ["Anna Muster"]
            )
        # Neither the recipients of copies nor contact details.
        self.assertNotIn("example.com", response.content.decode())

    def test_attendance_without_grades(self):
        self.invite(self.day, self.application, sent=timezone.now())
        self.client.force_authenticate(self.viewer)

        response = self.client.get(self.url("attendance"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"read_only", "competition", "referees"})
        self.assertEqual(
            set(response.data["referees"][0]),
            {"application", "name", "role_display", "attendance"},
        )

    def test_event_flags(self):
        self.client.force_authenticate(self.viewer)

        response = self.client.get(f"/api/events/{self.event.pk}/")
        self.assertEqual(response.status_code, 200, response.content)
        data = response.data

        self.assertTrue(data["can_view_details"])
        self.assertTrue(data["in_my_categories"])
        self.assertFalse(data["can_edit"])
        self.assertFalse(data["can_manage_accommodation"])
        self.assertFalse(data["can_download_expenses"])
        days = {c["id"]: c for c in data["competitions"]}
        for flag in (
            "can_view_applications",
            "can_view_invitation",
            "can_view_attendance",
        ):
            self.assertTrue(days[self.day.pk][flag])
            self.assertFalse(days[self.other_day.pk][flag])
        for competition in data["competitions"]:
            self.assertFalse(competition["can_invite"])
            self.assertFalse(competition["can_confirm_attendance"])
            self.assertFalse(competition["can_enter_grades"])


class TestViewerLimits(ViewerTestCase):
    def test_nothing_of_other_events(self):
        self.client.force_authenticate(self.viewer)

        for url in (
            f"/api/events/{self.foreign_event.pk}/applications/",
            self.url("invitation", self.foreign),
            self.url("attendance", self.foreign),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_nothing_of_other_days_of_the_event(self):
        self.apply(make_user("ben").referee, self.other_day)
        self.client.force_authenticate(self.viewer)

        response = self.client.get(f"/api/events/{self.event.pk}/applications/")

        self.assertEqual([a["competition"] for a in response.data], [self.day.pk])
        for name in ("invitation", "attendance"):
            with self.subTest(name=name):
                response = self.client.get(self.url(name, self.other_day))
                self.assertEqual(response.status_code, 403)

    def test_observers_of_another_category_still_read_every_day(self):
        self.apply(make_user("ben").referee, self.other_day)
        user = member_of("both", "Region 1 Viewer", "Region 2 Observer")
        self.client.force_authenticate(user)

        response = self.client.get(f"/api/events/{self.event.pk}/applications/")

        self.assertEqual(len(response.data), 2)

    def test_others_read_nothing(self):
        self.client.force_authenticate(self.nobody)

        for url in (
            f"/api/events/{self.event.pk}/applications/",
            self.url("invitation"),
            self.url("attendance"),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_attendance_only_once_started(self):
        day = make_competition(
            self.event,
            self.invitor.referee,
            ["Region 1"],
            start=timezone.now() + timedelta(days=2),
        )
        self.client.force_authenticate(self.viewer)

        self.assertEqual(self.client.get(self.url("attendance", day)).status_code, 403)

    def test_no_contest_feedback(self):
        self.invite(self.day, self.application, sent=timezone.now())
        self.client.force_authenticate(self.viewer)

        data = self.client.get(f"/api/events/{self.event.pk}/").data

        for competition in data["competitions"]:
            self.assertFalse(competition["can_give_feedback"])
        response = self.client.get(f"/api/feedback/form/?competition={self.day.pk}")
        self.assertEqual(response.status_code, 403)

    def test_changes_nothing(self):
        event = f"/api/events/{self.event.pk}"
        application = f"{event}/applications/{self.application.pk}/"
        requests = [
            ("post", f"{event}/applications/", {}),
            ("patch", application, {"status": Application.Status.DECLINED}),
            ("delete", application, None),
            ("put", self.url("invitation"), {}),
            ("post", self.url("invitation/send"), {}),
            ("post", self.url("invitation/mark-sent"), {}),
            ("post", self.url("invitation/email"), {}),
            ("post", self.url("invitation/conflicts"), {}),
            ("put", self.url("attendance"), {}),
            ("patch", f"{event}/status/", {"status": Event.Status.ARCHIVED}),
            ("delete", f"{event}/edit/", None),
        ]
        self.client.force_authenticate(self.viewer)

        for method, url, data in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, 403)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.INVITED)
        self.assertFalse(Invitation.objects.exists())

    def test_reads_nothing_else_of_the_event(self):
        event = f"/api/events/{self.event.pk}"
        self.client.force_authenticate(self.viewer)

        for url in (
            f"{event}/accommodation-requests/csv/",
            f"{event}/expenses/",
            f"{event}/expenses/log/",
            f"{event}/expenses/pdf/",
            "/api/mail/users/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        for perm in ("view_event", "change_event", "view_competition"):
            with self.subTest(perm=perm):
                self.assertFalse(
                    self.viewer.has_perm(f"competition.{perm}", self.event)
                )
        self.assertFalse(self.client.get("/api/grades/options/").data["can_list"])


class TestViewerAccommodation(ViewerTestCase):
    def setUp(self):
        super().setUp()
        self.offer = Accommodation.objects.create(
            event=self.event,
            name="Hotel",
            address=Address.objects.create(city="Bern"),
        )
        # Someone who applied only for the day the viewer doesn't see.
        other = make_user("ben", first_name="Ben", last_name="Other").referee
        self.apply(other, self.other_day)
        for referee in (self.referee, other):
            AccommodationRequest.objects.create(
                referee=referee, event=self.event, accommodation=self.offer
            )
        self.list_url = f"/api/events/{self.event.pk}/accommodation-requests/"

    def test_reads_the_requests_of_every_day(self):
        self.client.force_authenticate(self.viewer)

        response = self.client.get(self.list_url)

        self.assertEqual(
            [r["name"] for r in response.data], ["Anna Muster", "Ben Other"]
        )
        event = self.client.get(f"/api/events/{self.event.pk}/").data
        self.assertTrue(event["can_view_accommodation"])
        self.assertFalse(event["can_manage_accommodation"])

    def test_neither_downloads_nor_sends_them(self):
        self.client.force_authenticate(self.viewer)

        self.assertEqual(self.client.get(f"{self.list_url}csv/").status_code, 403)
        response = self.client.post(
            f"{self.list_url}email/", {"emails": ["a@example.com"]}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_others_do_not_read_them(self):
        self.client.force_authenticate(self.nobody)

        self.assertEqual(self.client.get(self.list_url).status_code, 403)

    def test_constant_queries(self):
        def count(name):
            self.client.force_authenticate(member_of(name, "Region 1 Viewer"))
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self.client.get(self.list_url).status_code, 200)
            return len(queries)

        few = count("few")
        for number in range(5):
            referee = make_user(f"guest{number}").referee
            self.apply(referee, self.day)
            AccommodationRequest.objects.create(
                referee=referee, event=self.event, accommodation=self.offer
            )

        self.assertEqual(count("many"), few)


class TestViewerQueries(ViewerTestCase):
    def test_constant_in_the_number_of_referees(self):
        invitation = self.invite(self.day, self.application, sent=timezone.now())
        draft = self.invite(self.day, self.application)
        urls = [
            self.url("invitation"),
            self.url("attendance"),
            f"/api/events/{self.event.pk}/applications/",
            f"/api/events/{self.event.pk}/",
        ]
        few = [self.count_for(url, "few") for url in urls]

        for number in range(5):
            referee = make_user(f"referee{number}").referee
            application = self.apply(referee, self.day)
            for row in (invitation, draft):
                InvitedReferee.objects.create(
                    invitation=row, application=application, travel_group=1
                )

        self.assertEqual([self.count_for(url, "many") for url in urls], few)

    def count_for(self, url, name):
        user = member_of(f"{name}{urls_key(url)}", "Region 1 Viewer")
        self.client.force_authenticate(user)
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get(url).status_code, 200)
        return len(queries)


def urls_key(url):
    return url.strip("/").replace("/", "-")
