"""The list of all grades for the Admin menu: who sees what, filters, order."""

from datetime import timedelta

from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import CompetitionCategory
from competition.models import Grade
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense


class GradeListTestCase(APITestCase):
    def setUp(self):
        now = timezone.now()
        self.boss = make_user("boss", is_staff=True)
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

    def test_staff_admins_and_observers_get_all_details_others_the_minimum(self):
        minimal = {
            "id",
            "event",
            "event_name",
            "event_start",
            "referee",
            "referee_name",
            "grade",
        }
        # Anna's grade has no score: others do not see it at all.
        rows = self.get(self.bert).data["results"]
        self.assertEqual(
            [r["id"] for r in rows], [self.bert_new.pk, self.exam_grade.pk]
        )
        self.assertTrue(all(set(r) == minimal for r in rows))
        for role in ("admins", "observers"):
            group = Group.objects.create(name=f"{role} group")
            CompetitionCategory.objects.create(name=f"Cat {role}", **{role: group})
            user = make_user(f"member_{role}")
            user.groups.add(group)
            user = User.objects.get(pk=user.pk)
            rows = self.get(user).data["results"]
            self.assertEqual(len(rows), 3, role)
            self.assertIn("entered_by_name", rows[0])
        self.assertEqual(len(self.get(make_superuser("root")).data["results"]), 3)

    def test_everyone_reads_the_scores_but_does_not_change_them(self):
        self.client.force_authenticate(self.anna)
        url = reverse("grade-detail", args=[self.bert_new.pk])
        self.assertEqual(self.client.get(url).data["grade"], "8.50")
        response = self.client.patch(url, {"grade": "1"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_pages_may_be_larger(self):
        response = self.get(self.boss, page_size=2)
        self.assertEqual(len(response.data["results"]), 2)

    def test_options_tell_who_may_list(self):
        for user, expected in ((self.anna, False), (self.boss, True)):
            self.client.force_authenticate(user)
            response = self.client.get(reverse("grade-options"))
            self.assertEqual(response.data, {"can_list": expected})

    def test_every_user_sees_all_grades_latest_first(self):
        # New event (5 days ago), exam (20 days), old event (40 days).
        self.assertEqual(
            self.ids(self.boss),
            [self.bert_new.pk, self.exam_grade.pk, self.anna_old.pk],
        )

    def test_notes_follow_the_usual_rules(self):
        group = Group.objects.create(name="watchers")
        CompetitionCategory.objects.create(name="Kata", observers=group)
        watcher = make_user("watcher")
        watcher.groups.add(group)
        watcher = User.objects.get(pk=watcher.pk)
        by_id = {g["id"]: g for g in self.get(watcher).data["results"]}
        row = by_id[self.anna_old.pk]
        self.assertNotIn("personal_note", row)
        self.client.force_authenticate(self.anna)
        (own,) = self.client.get(reverse("grades-user")).data
        self.assertEqual(own["personal_note"], "mine")

    def test_deleted_grades_are_left_out(self):
        self.bert_new.soft_delete()
        self.assertNotIn(self.bert_new.pk, self.ids(self.boss))

    def test_pages_of_one_hundred_at_most(self):
        Grade.objects.bulk_create(
            Grade(referee=self.anna.referee, grade="6.00") for _ in range(105)
        )
        response = self.get(self.boss)
        self.assertEqual(response.data["count"], 108)
        self.assertEqual(len(response.data["results"]), 100)
        self.assertIsNotNone(response.data["next"])
        # A larger page is not possible.
        response = self.get(self.boss, page_size=500)
        self.assertEqual(len(response.data["results"]), 100)
        response = self.get(self.boss, page=2)
        self.assertEqual(len(response.data["results"]), 8)
        self.assertIsNone(response.data["next"])

    def test_listing_does_not_query_per_grade(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.get(self.boss)
            return len(captured)

        self.get(self.boss)
        before = queries()
        for number in range(10):
            user = make_user(f"extra{number}")
            Grade.objects.create(event=self.new, referee=user.referee)
        self.assertEqual(queries(), before)

    def test_others_may_not_create_grades(self):
        competition = make_competition(self.old, self.bert.referee)
        self.client.force_authenticate(self.anna)
        response = self.client.post(
            reverse("grade-list"),
            {"competition": competition.pk, "referees": []},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)

    def test_grades_are_created_with_a_competition(self):
        self.client.force_authenticate(self.boss)
        response = self.client.post(reverse("grade-list"), {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class TestFilters(GradeListTestCase):
    def test_search_by_referee_or_event(self):
        self.assertEqual(
            self.ids(self.boss, search="bell"), [self.bert_new.pk, self.exam_grade.pk]
        )
        self.assertEqual(self.ids(self.boss, search="old cup"), [self.anna_old.pk])
        self.assertEqual(self.ids(self.boss, search="anna cup"), [self.anna_old.pk])
        self.assertEqual(self.ids(self.boss, search="anna open"), [])

    def test_event_and_referee(self):
        self.assertEqual(self.ids(self.boss, event=self.new.pk), [self.bert_new.pk])
        self.assertEqual(
            self.ids(self.boss, referee=self.anna.referee.pk), [self.anna_old.pk]
        )

    def test_kind(self):
        self.assertEqual(self.ids(self.boss, kind="exam"), [self.exam_grade.pk])
        self.assertEqual(
            self.ids(self.boss, kind="event"), [self.bert_new.pk, self.anna_old.pk]
        )

    def test_has_value(self):
        self.assertEqual(self.ids(self.boss, has_value="no"), [self.anna_old.pk])
        self.assertEqual(
            self.ids(self.boss, has_value="yes"), [self.bert_new.pk, self.exam_grade.pk]
        )

    def test_dates(self):
        today = timezone.now().date()
        after = (today - timedelta(days=25)).isoformat()
        before = (today - timedelta(days=15)).isoformat()
        self.assertEqual(
            self.ids(self.boss, date_after=after, date_before=before),
            [self.exam_grade.pk],
        )
        self.assertEqual(
            self.ids(self.boss, date_before=before),
            [self.exam_grade.pk, self.anna_old.pk],
        )

    def test_invalid_criteria(self):
        self.client.force_authenticate(self.boss)
        for params in (
            {"kind": "x"},
            {"has_value": "x"},
            {"event": "x"},
            {"date_after": "yesterday"},
            {"date_after": "2026-05-02", "date_before": "2026-05-01"},
        ):
            response = self.client.get(reverse("grade-list"), params)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, params)
