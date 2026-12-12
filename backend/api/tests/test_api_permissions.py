from datetime import date

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import Application
from competition.models import CompetitionCategory
from ref_sys.tests.factories import grant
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


class TestCompetitionApi(PermissionTestCase):
    def test_admin_changes_only_own_category(self):
        self.client.force_authenticate(self.admin1)
        url = reverse("competition-detail", args=[self.comp1.pk])
        self.assertEqual(self.client.patch(url, {"info": "x"}).status_code, 200)
        url = reverse("competition-detail", args=[self.comp2.pk])
        self.assertEqual(self.client.patch(url, {"info": "x"}).status_code, 403)

    def test_admin_cannot_move_competition_to_other_category(self):
        self.client.force_authenticate(self.admin1)
        url = reverse("competition-detail", args=[self.comp1.pk])
        response = self.client.patch(url, {"category": [self.region2.pk]})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_creates_only_in_own_category(self):
        self.client.force_authenticate(self.admin1)
        data = {
            "event": self.event.pk,
            "invitor": self.admin1.referee.pk,
            "minimum_level": self.regional.pk,
            "desired_level": self.regional.pk,
            "start": self.event.start.isoformat(),
            "duration": "08:00:00",
            "category": [self.region1.pk],
        }
        url = reverse("competition-create")
        self.assertEqual(self.client.post(url, data).status_code, 201)
        data["category"] = [self.region2.pk]
        self.assertEqual(self.client.post(url, data).status_code, 403)

    def region2_event(self):
        """An event with only a Region 2 day, which admin1 doesn't administer."""
        event = make_event("Region 2 Cup")
        make_competition(event, self.admin1.referee, ["Region 2"])
        return event

    def test_admin_adds_days_only_to_own_events(self):
        other = self.region2_event()
        self.client.force_authenticate(self.admin1)
        data = {
            "event": other.pk,
            "invitor": self.admin1.referee.pk,
            "minimum_level": self.regional.pk,
            "desired_level": self.regional.pk,
            "start": self.event.start.isoformat(),
            "duration": "08:00:00",
            "category": [self.region1.pk],
        }
        response = self.client.post(reverse("competition-create"), data)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(other.competitions.count(), 1)

    def test_admin_cannot_move_a_day_into_another_categorys_event(self):
        self.client.force_authenticate(self.admin1)
        url = reverse("competition-detail", args=[self.comp1.pk])
        response = self.client.patch(url, {"event": self.region2_event().pk})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.comp1.refresh_from_db()
        self.assertEqual(self.comp1.event, self.event)

    def test_admin_moves_a_day_between_own_events(self):
        other = make_event("Region 1 Cup")
        make_competition(other, self.admin1.referee, ["Region 1"])
        self.client.force_authenticate(self.admin1)
        url = reverse("competition-detail", args=[self.comp1.pk])
        response = self.client.patch(url, {"event": other.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.comp1.refresh_from_db()
        self.assertEqual(self.comp1.event, other)

    def test_staff_changes_any_competition(self):
        staff = member_of("staff")
        staff.is_staff = True
        staff.save()
        self.client.force_authenticate(staff)
        url = reverse("competition-detail", args=[self.comp2.pk])
        response = self.client.patch(url, {"info": "x", "category": [self.region1.pk]})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.comp2.refresh_from_db()
        self.assertEqual(self.comp2.info, "x")
        self.assertEqual(list(self.comp2.category.all()), [self.region1])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_observer_cannot_change(self):
        self.client.force_authenticate(self.observer1)
        url = reverse("competition-detail", args=[self.comp1.pk])
        self.assertEqual(self.client.patch(url, {"info": "x"}).status_code, 403)

    def test_observer_sees_applications_of_own_category_only(self):
        Application.objects.create(user=self.referee.referee, competition=self.comp1)
        self.client.force_authenticate(self.observer1)

        url = reverse("competition-applications", args=[self.comp1.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        url = reverse("competition-applications", args=[self.comp2.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_regular_user_cannot_see_applications_of_competition(self):
        self.client.force_authenticate(self.referee)
        url = reverse("competition-applications", args=[self.comp1.pk])
        self.assertEqual(self.client.get(url).status_code, 404)


class TestApplicationApi(PermissionTestCase):
    def test_user_creates_and_changes_own_application(self):
        Examination.create(self.other, license=self.regional, date=date(2024, 5, 1))
        self.other.groups.add(self.region2.members)
        self.client.force_authenticate(self.other)
        response = self.client.post(
            reverse("application-create-list"),
            {"competition": self.comp2.pk, "user": self.other.referee.pk},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        url = reverse("application-detail", args=[response.data["id"]])
        response = self.client.patch(url, {"status": Application.Status.SELECTED})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        application = Application.objects.get(pk=response.data["id"])
        # Status is set by competition admins only.
        self.assertEqual(application.status, Application.Status.APPLIED)

    def test_user_cannot_move_application(self):
        application = Application.objects.create(
            user=self.other.referee, competition=self.comp1
        )
        self.client.force_authenticate(self.other)
        url = reverse("application-detail", args=[application.pk])
        response = self.client.patch(url, {"competition": self.comp2.pk})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_user_cannot_change_others_application(self):
        application = Application.objects.create(
            user=self.referee.referee, competition=self.comp1
        )
        self.client.force_authenticate(self.other)
        url = reverse("application-detail", args=[application.pk])
        response = self.client.patch(url, {"status": Application.Status.SELECTED})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_manages_applications_of_own_category(self):
        app1 = Application.objects.create(
            user=self.referee.referee, competition=self.comp1
        )
        app2 = Application.objects.create(
            user=self.referee.referee, competition=self.comp2
        )
        self.client.force_authenticate(self.admin1)
        data = {"status": Application.Status.SELECTED}

        url = reverse("application-manage", args=[app1.pk])
        self.assertEqual(self.client.patch(url, data).status_code, 200)
        app1.refresh_from_db()
        self.assertEqual(app1.status, Application.Status.SELECTED)

        url = reverse("application-manage", args=[app2.pk])
        self.assertEqual(self.client.patch(url, data).status_code, 404)

    def test_commission_manages_applications_of_every_category(self):
        # A staff member with the model permission isn't limited to the
        # categories of their groups (it was a 404 before).
        application = Application.objects.create(
            user=self.referee.referee, competition=self.comp2
        )
        staff = member_of("staff")
        staff.is_staff = True
        staff.save()
        staff = grant(staff, "change_application")
        self.client.force_authenticate(staff)

        url = reverse("application-manage", args=[application.pk])
        response = self.client.patch(url, {"status": Application.Status.SELECTED})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.SELECTED)

    def test_observer_cannot_manage_applications(self):
        application = Application.objects.create(
            user=self.referee.referee, competition=self.comp1
        )
        self.client.force_authenticate(self.observer1)
        url = reverse("application-manage", args=[application.pk])
        response = self.client.patch(url, {"status": Application.Status.SELECTED})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class TestLicenseAndExaminationApi(PermissionTestCase):
    def test_only_national_admin_creates_licenses(self):
        url = reverse("license-list")
        self.client.force_authenticate(self.admin1)
        self.assertEqual(self.client.post(url, {"name": "New"}).status_code, 403)
        self.client.force_authenticate(self.national_admin)
        self.assertEqual(self.client.post(url, {"name": "New"}).status_code, 201)

    def test_only_national_admin_changes_licenses(self):
        url = reverse("license-detail", args=[self.regional.pk])
        self.client.force_authenticate(self.admin1)
        self.assertEqual(self.client.patch(url, {"name": "X"}).status_code, 403)
        self.client.force_authenticate(self.national_admin)
        self.assertEqual(self.client.patch(url, {"name": "X"}).status_code, 200)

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
