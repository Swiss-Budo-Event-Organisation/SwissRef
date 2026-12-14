"""
Soft delete of single grades and exams (#74): deleting only marks them
deleted, they are hidden from the app, and superusers restore them in the
Django admin.
"""

from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts import deletion
from competition.models import Grade
from helper.models import Address
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense


class SoftDeleteTestCase(APITestCase):
    def setUp(self):
        self.anna = make_user("anna")
        self.event = make_event()
        self.grade = Grade.objects.create(
            event=self.event, referee=self.anna.referee, grade=8
        )
        self.regional = RefereeLicense.objects.get(name="Regional")
        self.exam = Examination.create(
            self.anna,
            license=self.regional,
            date=date(2026, 5, 1),
            grade=self.grade,
        )


class TestDeleteGrade(SoftDeleteTestCase):
    def test_hidden_after_deletion(self):
        self.grade.soft_delete()
        self.client.force_authenticate(self.anna)
        response = self.client.get(reverse("grades-user"))
        self.assertEqual(response.data, [])
        response = self.client.get(reverse("grades-public"), {"event": self.event.pk})
        self.assertEqual(response.data["results"], [])
        response = self.client.get(reverse("grade-detail", args=[self.grade.pk]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_exam_no_longer_shows_the_deleted_grade(self):
        self.grade.soft_delete()
        self.client.force_authenticate(self.anna)
        response = self.client.get(reverse("examinations-user"))
        (exam,) = response.data
        self.assertIsNone(exam["grade"])
        self.assertIsNone(exam["grade_value"])
        # The link stays, for a restore.
        self.exam.refresh_from_db()
        self.assertEqual(self.exam.grade_id, self.grade.pk)

    def test_a_new_grade_for_the_same_event(self):
        self.grade.soft_delete()
        Grade.objects.create(event=self.event, referee=self.anna.referee, grade=9)
        self.assertEqual(Grade.all_objects.count(), 2)

    def test_can_delete_flag(self):
        staff = make_user("staff", is_staff=True)
        url = reverse("grade-detail", args=[self.grade.pk])
        self.client.force_authenticate(staff)
        self.assertFalse(self.client.get(url).data["can_delete"])
        self.client.force_authenticate(grant(staff, "delete_grade"))
        self.assertTrue(self.client.get(url).data["can_delete"])


class TestDeleteExamination(SoftDeleteTestCase):
    def url(self):
        return reverse("examination-detail", args=[self.exam.pk])

    def test_deleting_takes_the_delete_permission(self):
        for user in (
            self.anna,
            make_user("staff", is_staff=True),
            grant(make_user("examiner"), "add_examination", "change_examination"),
        ):
            self.client.force_authenticate(user)
            response = self.client.delete(self.url())
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(self.exam.deleted)

    def test_marked_deleted(self):
        self.client.force_authenticate(
            grant(make_user("commission"), "delete_examination")
        )
        response = self.client.delete(self.url())
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Examination.objects.exists())
        self.assertTrue(Examination.all_objects.get().deleted)
        # The grade stays.
        self.assertTrue(Grade.objects.filter(pk=self.grade.pk).exists())

    def test_deleted_exam_counts_for_no_license(self):
        self.assertEqual(self.anna.referee.highest_license(), self.regional)
        self.exam.soft_delete()
        self.assertIsNone(self.anna.referee.highest_license())
        self.client.force_authenticate(self.anna)
        response = self.client.get(reverse("examinations-user"))
        self.assertEqual(response.data, [])

    def test_address_of_a_deleted_exam_is_kept(self):
        address = Address.objects.create(street="Dojo Street", city="Bern")
        self.exam.address = address
        self.exam.save()
        self.exam.soft_delete()
        Address.objects.delete_unused(address.pk)
        self.assertTrue(Address.objects.filter(pk=address.pk).exists())


class TestAnonymisation(SoftDeleteTestCase):
    def test_deleted_grades_and_exams_go_too(self):
        failed = Examination.create(
            self.anna, license=self.regional, date=date(2026, 1, 1), passed=False
        )
        failed.soft_delete()
        self.grade.soft_delete()
        deletion.delete_account(self.anna, notify=False)
        deletion.anonymise(User.objects.get(pk=self.anna.pk))
        self.assertFalse(Grade.all_objects.exists())
        self.assertEqual(list(Examination.all_objects.all()), [self.exam])


class TestRestoreInAdmin(TestCase):
    def setUp(self):
        self.anna = make_user("anna")
        self.event = make_event()
        self.grade = Grade.objects.create(
            event=self.event, referee=self.anna.referee, grade=8
        )
        self.grade.soft_delete()
        self.exam = Examination.create(
            self.anna,
            license=RefereeLicense.objects.get(name="Regional"),
            date=date(2026, 5, 1),
        )
        self.exam.soft_delete()
        self.superuser = make_superuser()

    def restore(self, model, *objs):
        meta = model._meta
        return self.client.post(
            reverse(f"admin:{meta.app_label}_{meta.model_name}_changelist"),
            {"action": "restore", "_selected_action": [obj.pk for obj in objs]},
            follow=True,
        )

    def test_deleted_entries_are_listed(self):
        self.client.force_login(self.superuser)
        response = self.client.get(reverse("admin:competition_grade_changelist"))
        self.assertContains(response, f"/{self.grade.pk}/change/")
        response = self.client.get(reverse("admin:referee_examination_changelist"))
        self.assertContains(response, f"/{self.exam.pk}/change/")

    def test_superuser_restores(self):
        self.client.force_login(self.superuser)
        self.restore(Grade, self.grade)
        self.restore(Examination, self.exam)
        self.grade.refresh_from_db()
        self.exam.refresh_from_db()
        self.assertFalse(self.grade.deleted)
        self.assertFalse(self.exam.deleted)

    def test_not_restored_over_a_newer_grade(self):
        newer = Grade.objects.create(event=self.event, referee=self.anna.referee)
        self.client.force_login(self.superuser)
        response = self.restore(Grade, self.grade)
        self.assertContains(response, "was not restored")
        self.grade.refresh_from_db()
        self.assertTrue(self.grade.deleted)
        self.assertFalse(Grade.objects.exclude(pk=newer.pk).exists())

    def test_only_superusers_restore(self):
        staff = make_user("staff", is_staff=True)
        staff = grant(staff, "view_grade", "change_grade", "delete_grade")
        self.client.force_login(staff)
        response = self.client.get(reverse("admin:competition_grade_changelist"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'value="restore"')
        self.restore(Grade, self.grade)
        self.grade.refresh_from_db()
        self.assertTrue(self.grade.deleted)
