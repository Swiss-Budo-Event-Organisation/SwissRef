"""
Grades and exams are read-only four weeks after they were recorded (#74),
except for staff members; the personal note can always be changed.
"""

from datetime import timedelta

from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from api.tests.test_grades import GradeTestCase
from competition.grades import EDIT_WINDOW
from competition.models import Application
from competition.models import CompetitionCategory
from competition.models import Grade
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense


def age(entry, by=EDIT_WINDOW + timedelta(minutes=1)):
    """Pretend the grade or exam was recorded `by` ago."""
    type(entry).objects.filter(pk=entry.pk).update(created=timezone.now() - by)
    entry.refresh_from_db()


class EditWindowTestCase(GradeTestCase):
    def setUp(self):
        super().setUp()
        self.regional = RefereeLicense.objects.get(name="Regional")
        self.regional.examiners = Group.objects.create(name="Regional examiners")
        self.regional.save()
        self.hanna.user.groups.add(self.regional.examiners)
        self.staff.groups.add(self.regional.examiners)
        self.attend((self.anna, "attended"), (self.eva, "attended"))
        response = self.save_grades(
            {
                "application": self.application(self.anna).pk,
                "grade": "8",
                "feedback_note": "Good",
            },
            {
                "application": self.application(self.eva).pk,
                "grade": "7",
                "exam": {"license": self.regional.pk, "passed": True},
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.anna_grade = Grade.objects.get(referee=self.anna)
        self.eva_grade = Grade.objects.get(referee=self.eva)
        self.exam = Examination.objects.get()
        self.anna_grade.personal_note = "Mine"
        self.anna_grade.save()

    def patch(self, user, **data):
        self.client.force_authenticate(user)
        return self.client.patch(
            reverse("grade-detail", args=[self.anna_grade.pk]), data, format="json"
        )


class TestGradeDetail(EditWindowTestCase):
    def test_editable_within_four_weeks(self):
        age(self.anna_grade, EDIT_WINDOW - timedelta(hours=1))
        response = self.patch(self.hanna.user, grade="9", admin_note="Fine")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_read_only_afterwards(self):
        age(self.anna_grade)
        category_admin = self.make_category_admin()
        for user, field in (
            (self.hanna.user, "grade"),
            (self.hanna.user, "feedback_note"),
            (self.hanna.user, "admin_note"),
            (category_admin, "admin_note"),
        ):
            with self.subTest(user=user.username, field=field):
                response = self.patch(user, **{field: "9"})
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.hanna.user)
        data = self.client.get(reverse("grade-detail", args=[self.anna_grade.pk])).data
        self.assertFalse(data["can_edit_grade"])
        self.assertFalse(data["can_edit_admin_note"])

    def test_staff_still_edit(self):
        age(self.anna_grade)
        response = self.patch(self.staff, grade="9", admin_note="Late")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.anna_grade.refresh_from_db()
        self.assertEqual(self.anna_grade.admin_note, "Late")

    def test_personal_note_always(self):
        age(self.anna_grade, timedelta(days=400))
        self.client.force_authenticate(self.anna.user)
        response = self.client.patch(
            reverse("grades-user-note", args=[self.anna_grade.pk]),
            {"personal_note": "Still mine"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["can_edit_personal_note"])

    def make_category_admin(self):
        user = make_user("admin")
        user.groups.add(CompetitionCategory.objects.get(name="National").admins)
        return user


class TestGradesStep(EditWindowTestCase):
    def entry(self, referee, **data):
        return {"application": self.application(referee).pk, **data}

    def test_old_grade_rejected(self):
        age(self.anna_grade)
        for data in ({"grade": "9"}, {"feedback_note": "x"}, {"admin_note": "x"}):
            with self.subTest(**data):
                response = self.save_grades(self.entry(self.anna, **data))
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("four weeks", str(response.data))
        self.anna_grade.refresh_from_db()
        self.assertEqual(self.anna_grade.grade, 8)

    def test_unchanged_old_grade_is_fine(self):
        age(self.anna_grade)
        response = self.save_grades(self.entry(self.anna, grade="8.00"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_old_exam_rejected(self):
        age(self.exam)
        response = self.save_grades(
            self.entry(self.eva, exam={"license": self.regional.pk, "passed": False})
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Examination.objects.get().passed)
        response = self.save_grades(self.entry(self.eva, exam=None))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Examination.objects.exists())

    def test_staff_still_change_both(self):
        age(self.anna_grade)
        age(self.exam)
        self.client.force_authenticate(self.staff)
        response = self.save_grades(
            self.entry(self.anna, grade="9"),
            self.entry(self.eva, exam={"license": self.regional.pk, "passed": False}),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(Examination.objects.get().passed)

    def test_overview_marks_locked_rows(self):
        age(self.anna_grade)
        response = self.client.get(self.url())
        rows = {row["name"]: row for row in response.data["referees"]}
        self.assertTrue(rows["Anna Arm"]["locked"])
        self.assertFalse(rows["Anna Arm"]["can_grade"])
        self.assertFalse(rows["Eva Exam"]["locked"])
        self.assertTrue(rows["Eva Exam"]["can_grade"])
        self.client.force_authenticate(self.staff)
        response = self.client.get(self.url())
        rows = {row["name"]: row for row in response.data["referees"]}
        self.assertFalse(rows["Anna Arm"]["locked"])


class TestAttendanceStep(EditWindowTestCase):
    def test_old_grade_not_removed_by_a_no_show(self):
        age(self.anna_grade)
        response = self.attend((self.anna, "no_show"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Grade.objects.filter(pk=self.anna_grade.pk).exists())
        # Nothing is saved.
        self.assertEqual(
            self.application(self.anna).status, Application.Status.PARTICIPATED
        )

    def test_staff_remove_it(self):
        age(self.anna_grade)
        self.client.force_authenticate(self.staff)
        response = self.attend((self.anna, "no_show"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["removed_grades"], ["Anna Arm"])
