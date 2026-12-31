from datetime import date

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import Application
from competition.models import CompetitionCategory
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_location
from ref_sys.tests.factories import member_of
from referee.models import Examination
from referee.models import RefereeLicense


class PermissionTestCase(APITestCase):
    def setUp(self):
        self.region1 = CompetitionCategory.objects.get(name="Region 1")
        self.region2 = CompetitionCategory.objects.get(name="Region 2")
        self.regional = RefereeLicense.objects.get(name="Regional")
        self.national_a = RefereeLicense.objects.get(name="National A")

        self.admin1 = member_of("admin1", "Region 1 Admin")
        self.observer1 = member_of("observer1", "Region 1 Observer")
        self.national_admin = member_of("national", "National Admin")
        self.referee = member_of("referee", "Region 1")
        self.other = member_of("other")
        self.examiner = member_of("examiner", "Examiner Regional")

        self.event = make_event("Cup", location=make_location("Hall"))
        self.comp1 = self._competition(self.region1)
        self.comp2 = self._competition(self.region2)

    def _competition(self, category):
        return make_competition(
            self.event,
            self.admin1.referee,
            [category.name],
            desired_level=self.regional,
            application_open=None,
            application_close=None,
        )


class TestApplicationApi(PermissionTestCase):
    def test_user_applies(self):
        Examination.create(self.other, license=self.regional, date=date(2024, 5, 1))
        self.other.groups.add(self.region2.members)
        self.client.force_authenticate(self.other)
        response = self.client.post(
            reverse("application-create-list"),
            {"competition": self.comp2.pk, "user": self.other.referee.pk},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        application = Application.objects.get(pk=response.data["id"])
        # Status is set by competition admins only.
        self.assertEqual(application.status, Application.Status.APPLIED)


class TestLicenseAndExaminationApi(PermissionTestCase):
    def test_everyone_lists_licenses(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(reverse("license-list")).status_code, 200)

    def test_examiner_creates_exams_for_own_licenses_only(self):
        self.client.force_authenticate(self.examiner)
        url = reverse("examination-create")
        data = {
            "candidate": self.referee.referee.pk,
            "license": self.regional.pk,
            "date": "2026-11-01",
        }
        self.assertEqual(self.client.post(url, data).status_code, 201)
        data["license"] = self.national_a.pk
        self.assertEqual(self.client.post(url, data).status_code, 403)
        self.assertEqual(Examination.objects.count(), 1)

    def test_non_examiner_cannot_create_exams(self):
        self.client.force_authenticate(self.admin1)
        data = {
            "candidate": self.referee.referee.pk,
            "license": self.regional.pk,
            "date": "2026-11-01",
        }
        response = self.client.post(reverse("examination-create"), data)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
