"""Why a user may not apply, and applying again after withdrawing."""

from datetime import timedelta

from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import Application
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of
from referee.models import Examination
from referee.models import RefereeLicense


def qualify(user, name="National B"):
    Examination.objects.create(
        candidate=user.referee,
        license=RefereeLicense.objects.get(name=name),
        date="2020-01-01",
    )


class TestApplyBlocked(APITestCase):
    def setUp(self):
        invitor = make_user("invitor").referee
        self.event = make_event("Open")
        self.competition = make_competition(self.event, invitor, ["Region 1"])

    def blocked(self, user):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("event-list-future"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        (competition,) = response.data[0]["competitions"]
        return competition["apply_blocked"], competition["can_apply"]

    def test_a_qualified_member_may_apply(self):
        user = member_of("anna", "Region 1")
        qualify(user)
        self.assertEqual(self.blocked(user), (None, True))

    def test_not_a_member_of_the_category(self):
        user = member_of("ben", "Region 2")
        qualify(user)
        self.assertEqual(self.blocked(user), ("category", False))

    def test_without_the_permission(self):
        Group.objects.get(name="Region 1").permissions.clear()
        user = member_of("cleo", "Region 1")
        qualify(user)
        self.assertEqual(self.blocked(user), ("permission", False))

    def test_license_too_low_still_counts_as_can_apply(self):
        user = member_of("dan", "Region 1")
        self.assertEqual(self.blocked(user), ("license", True))

    def test_a_higher_license_is_enough(self):
        user = member_of("eve", "Region 1")
        qualify(user, "IJF Continental")
        self.assertEqual(self.blocked(user), (None, True))


class TestApplyAgain(APITestCase):
    def setUp(self):
        invitor = make_user("invitor").referee
        self.user = member_of("jane", "National")
        qualify(self.user)
        self.competition = make_competition(make_event("Open"), invitor)
        self.client.force_authenticate(self.user)
        self.url = reverse("application-create-list")

    def apply(self):
        return self.client.post(
            self.url,
            {"user": self.user.referee.pk, "competition": self.competition.pk},
            format="json",
        )

    def test_applying_after_withdrawing_reuses_the_application(self):
        first = self.apply()
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        application = Application.objects.get(pk=first.data["id"])
        self.client.post(reverse("application-cancel", args=[application.pk]))
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.CANCELLED)

        again = self.apply()

        self.assertEqual(again.status_code, status.HTTP_201_CREATED)
        self.assertEqual(again.data["id"], application.pk)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.APPLIED)
        self.assertEqual(Application.objects.count(), 1)

    def test_a_second_application_is_still_refused(self):
        self.apply()
        response = self.apply()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Application.objects.count(), 1)

    def test_not_again_once_registration_closed(self):
        self.apply()
        application = Application.objects.get()
        self.client.post(reverse("application-cancel", args=[application.pk]))
        self.competition.application_close = timezone.now() - timedelta(hours=1)
        self.competition.save()
        response = self.apply()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.CANCELLED)


class TestInMyCategories(APITestCase):
    def setUp(self):
        invitor = make_user("invitor").referee
        self.event = make_event("Open")
        make_competition(self.event, invitor, ["Region 1"])

    def mine(self, username, *groups):
        user = member_of(username, *groups)
        self.client.force_authenticate(user)
        response = self.client.get(reverse("event-list-future"))
        return response.data[0]["in_my_categories"]

    def test_members_admins_and_observers_of_a_category(self):
        for group in ("Region 1", "Region 1 Admin", "Region 1 Observer"):
            with self.subTest(group=group):
                self.assertTrue(self.mine(group.replace(" ", "-"), group))

    def test_others_are_not(self):
        self.assertFalse(self.mine("other", "Region 2", "Region 2 Admin"))
