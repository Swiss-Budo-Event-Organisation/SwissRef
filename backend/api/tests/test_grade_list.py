"""The list of all grades for the Admin menu: who sees what, filters, order."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import Grade
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense


class GradeListTestCase(APITestCase):
    def setUp(self):
        now = timezone.now()
        self.anna = make_user("anna", first_name="Anna", last_name="Ames")
        self.bert = make_user("bert", first_name="Bert", last_name="Bell")
        self.old = make_event("Old Cup", start=now - timedelta(days=40))
        self.new = make_event("New Open", start=now - timedelta(days=5))
        self.anna_old = Grade.objects.create(
            event=self.old,
            referee=self.anna.referee,
            grade=None,
            admin_note="hidden",
            personal_note="mine",
        )
        self.bert_new = Grade.objects.create(
            event=self.new, referee=self.bert.referee, grade="8.50"
        )
        self.exam_grade = Grade.objects.create(referee=self.bert.referee, grade="7.00")
        Examination.objects.create(
            candidate=self.bert.referee,
            license=RefereeLicense.objects.get(name="Regional"),
            date=now.date() - timedelta(days=20),
            grade=self.exam_grade,
        )

    def get(self, user=None, **params):
        if user is not None:
            self.client.force_authenticate(user)
        return self.client.get(reverse("grade-list"), params)

    def ids(self, user, **params):
        response = self.get(user, **params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [grade["id"] for grade in response.data["results"]]


class TestList(GradeListTestCase):
    def test_login_is_required(self):
        self.assertEqual(self.get().status_code, status.HTTP_401_UNAUTHORIZED)

    def test_every_user_sees_all_grades_latest_first(self):
        # New event (5 days ago), exam (20 days), old event (40 days).
        self.assertEqual(
            self.ids(self.anna),
            [self.bert_new.pk, self.exam_grade.pk, self.anna_old.pk],
        )

    def test_notes_follow_the_usual_rules(self):
        by_id = {g["id"]: g for g in self.get(self.bert).data["results"]}
        row = by_id[self.anna_old.pk]
        self.assertNotIn("admin_note", row)
        self.assertNotIn("personal_note", row)
        self.client.force_authenticate(self.anna)
        row = {g["id"]: g for g in self.get().data["results"]}[self.anna_old.pk]
        self.assertEqual(row["personal_note"], "mine")

    def test_deleted_grades_are_left_out(self):
        self.bert_new.soft_delete()
        self.assertNotIn(self.bert_new.pk, self.ids(self.anna))

    def test_pages_of_twenty(self):
        for _ in range(25):
            Grade.objects.create(referee=self.anna.referee, grade="6.00")
        response = self.get(self.anna)
        self.assertEqual(response.data["count"], 28)
        self.assertEqual(len(response.data["results"]), 20)

    def test_listing_does_not_query_per_grade(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.get(self.anna)
            return len(captured)

        self.get(self.anna)
        before = queries()
        for number in range(10):
            user = make_user(f"extra{number}")
            Grade.objects.create(event=self.new, referee=user.referee)
        self.assertEqual(queries(), before)

    def test_the_list_cannot_be_written(self):
        self.client.force_authenticate(self.anna)
        response = self.client.post(reverse("grade-list"), {})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


class TestFilters(GradeListTestCase):
    def test_search_by_referee_or_event(self):
        self.assertEqual(
            self.ids(self.anna, search="bell"), [self.bert_new.pk, self.exam_grade.pk]
        )
        self.assertEqual(self.ids(self.anna, search="old cup"), [self.anna_old.pk])
        self.assertEqual(self.ids(self.anna, search="anna cup"), [self.anna_old.pk])
        self.assertEqual(self.ids(self.anna, search="anna open"), [])

    def test_event_and_referee(self):
        self.assertEqual(self.ids(self.anna, event=self.new.pk), [self.bert_new.pk])
        self.assertEqual(
            self.ids(self.anna, referee=self.anna.referee.pk), [self.anna_old.pk]
        )

    def test_kind(self):
        self.assertEqual(self.ids(self.anna, kind="exam"), [self.exam_grade.pk])
        self.assertEqual(
            self.ids(self.anna, kind="event"), [self.bert_new.pk, self.anna_old.pk]
        )

    def test_has_value(self):
        self.assertEqual(self.ids(self.anna, has_value="no"), [self.anna_old.pk])
        self.assertEqual(
            self.ids(self.anna, has_value="yes"), [self.bert_new.pk, self.exam_grade.pk]
        )

    def test_dates(self):
        today = timezone.now().date()
        after = (today - timedelta(days=25)).isoformat()
        before = (today - timedelta(days=15)).isoformat()
        self.assertEqual(
            self.ids(self.anna, date_after=after, date_before=before),
            [self.exam_grade.pk],
        )
        self.assertEqual(
            self.ids(self.anna, date_before=before),
            [self.exam_grade.pk, self.anna_old.pk],
        )

    def test_invalid_criteria(self):
        self.client.force_authenticate(self.anna)
        for params in (
            {"kind": "x"},
            {"has_value": "x"},
            {"event": "x"},
            {"date_after": "yesterday"},
            {"date_after": "2026-05-02", "date_before": "2026-05-01"},
        ):
            response = self.client.get(reverse("grade-list"), params)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, params)
