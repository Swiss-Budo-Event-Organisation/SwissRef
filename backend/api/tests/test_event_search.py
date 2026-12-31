from datetime import datetime
from datetime import timedelta

from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import Application
from competition.models import CompetitionCategory
from competition.models import Event
from helper.models import Address
from helper.models import Location
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user

Status = Event.Status


def at(day):
    return timezone.make_aware(datetime(2030, 6, day, 9))


class TestSearchEvents(APITestCase):
    def setUp(self):
        self.user = make_user("admin")
        self.user.groups.add(Group.objects.get(name="Region 1 Admin"))
        self.client.force_authenticate(self.user)
        zurich = Location.objects.create(
            name="Sporthalle",
            description="Entrance at the back",
            address=Address.objects.create(
                street="Seestrasse", area_code="8000", city="Zürich"
            ),
        )
        bern = Location.objects.create(
            name="Dojo", address=Address.objects.create(street="Main", city="Bern")
        )
        self.open = make_event("Open", start=at(1), end=at(2), location=zurich)
        self.cup = make_event("Cup", start=at(10), location=bern, status=Status.HIDDEN)
        self.old = make_event(
            "Old", start=at(20), location=bern, status=Status.ARCHIVED
        )
        make_competition(self.open, self.user.referee, ["Region 1"])
        make_competition(self.cup, self.user.referee, ["Region 2"])

    def search(self, **params):
        response = self.client.get(reverse("event-search"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [e["name"] for e in response.data]

    def test_without_criteria_finds_all(self):
        self.assertEqual(self.search(), ["Old", "Cup", "Open"])

    def test_date_range_finds_events_taking_place_in_it(self):
        self.assertEqual(
            self.search(start_after="2030-06-02", start_before="2030-06-10"),
            ["Cup", "Open"],
        )
        self.assertEqual(self.search(start_after="2030-06-11"), ["Old"])

    def test_location_matches_every_word_in_any_field(self):
        self.assertEqual(self.search(location="zür 8000"), ["Open"])
        self.assertEqual(self.search(location="back sporthalle"), ["Open"])
        self.assertEqual(self.search(location="dojo"), ["Old", "Cup"])
        self.assertEqual(self.search(location="dojo zürich"), [])

    def test_status_may_be_repeated(self):
        self.assertEqual(
            self.search(status=[Status.HIDDEN, Status.ARCHIVED]), ["Old", "Cup"]
        )

    def test_category(self):
        region2 = CompetitionCategory.objects.get(name="Region 2")
        self.assertEqual(self.search(category=region2.pk), ["Cup"])

    def test_all_criteria_must_match(self):
        region1 = CompetitionCategory.objects.get(name="Region 1")
        self.assertEqual(
            self.search(category=region1.pk, status=Status.HIDDEN, location="bern"),
            [],
        )

    def test_result_fields(self):
        response = self.client.get(reverse("event-search"), {"location": "zürich"})
        [event] = response.data
        self.assertEqual(event["status"], Status.ACTIVE)
        self.assertEqual(event["categories"], ["Region 1"])
        self.assertEqual(event["location"]["name"], "Sporthalle")
        self.assertTrue(event["can_edit"])
        self.assertTrue(event["can_delete"])
        [cup] = self.client.get(reverse("event-search"), {"status": 1}).data
        self.assertFalse(cup["can_delete"])

    def test_invalid_parameters(self):
        for params in (
            {"status": "x"},
            {"status": "9"},
            {"start_after": "tomorrow"},
            {"start_after": "2030-06-02", "start_before": "2030-06-01"},
        ):
            with self.subTest(params=params):
                response = self.client.get(reverse("event-search"), params)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_for_those_who_may_delete_events(self):
        self.client.force_authenticate(make_user("ref"))
        response = self.client.get(reverse("event-search"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class TestArchivedEventIsReadOnly(APITestCase):
    def setUp(self):
        self.staff = make_user("staff", is_staff=True)
        self.client.force_authenticate(self.staff)
        self.event = make_event(start=timezone.now() - timedelta(days=1))
        self.competition = make_competition(
            self.event,
            self.staff.referee,
            application_close=None,
        )
        self.application = Application.objects.create(
            user=self.staff.referee, competition=self.competition
        )
        self.event.archive()

    def assertConflict(self, response):
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, response.data)

    def test_event_and_its_days_cannot_be_changed(self):
        url = reverse("event-edit", args=[self.event.pk])
        self.assertConflict(self.client.put(url, {}, format="json"))

    def test_applications_cannot_be_added_or_changed(self):
        self.assertConflict(
            self.client.post(
                reverse("event-applications", args=[self.event.pk]),
                {"user": self.staff.pk, "competition": self.competition.pk},
                format="json",
            )
        )
        url = reverse(
            "event-application-detail", args=[self.event.pk, self.application.pk]
        )
        self.assertConflict(self.client.patch(url, {"status": -2}, format="json"))
        self.assertConflict(self.client.delete(url))
        self.assertConflict(
            self.client.post(reverse("application-cancel", args=[self.application.pk]))
        )

    def test_invitation_and_attendance_cannot_be_saved(self):
        invitation = {"referees": [], "subject": "Invitation"}
        url = reverse("competition-invitation", args=[self.competition.pk])
        self.assertConflict(self.client.put(url, invitation, format="json"))
        url = reverse("competition-attendance", args=[self.competition.pk])
        self.assertConflict(self.client.put(url, {"referees": []}, format="json"))

    def test_reading_still_works(self):
        for url in (
            reverse("event-detail", args=[self.event.pk]),
            reverse("event-edit", args=[self.event.pk]),
            reverse("event-applications", args=[self.event.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)

    def test_unarchived_event_can_be_changed_again(self):
        response = self.client.patch(
            reverse("event-status", args=[self.event.pk]),
            {"status": Status.ACTIVE},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        url = reverse(
            "event-application-detail", args=[self.event.pk, self.application.pk]
        )
        response = self.client.patch(url, {"status": -2}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
