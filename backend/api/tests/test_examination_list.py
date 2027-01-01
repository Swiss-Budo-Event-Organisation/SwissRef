"""
The list of examinations for the Admin menu: who sees which examinations,
filters, the read-only detail and recording an examination with a new grade.
"""

from datetime import date
from datetime import timedelta

from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.models import Application
from competition.models import Grade
from helper.models import Address
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of
from referee.models import Examination
from referee.models import RefereeLicense


class ExaminationListTestCase(APITestCase):
    def setUp(self):
        self.regional = RefereeLicense.objects.get(name="Regional")
        self.national = RefereeLicense.objects.get(name="National B")
        self.regional.examiners = Group.objects.create(name="Regional examiners")
        self.regional.save()
        self.anna = member_of("anna", "Region 1", first_name="Anna", last_name="Ames")
        self.bert = member_of("bert", "Region 2", first_name="Bert", last_name="Bell")
        self.carl = make_user("carl", first_name="Carl", last_name="Cox")
        self.anna_exam = Examination.objects.create(
            candidate=self.anna.referee,
            license=self.regional,
            date=date(2026, 3, 1),
            chief_examiner=self.carl.referee,
        )
        self.bert_exam = Examination.objects.create(
            candidate=self.bert.referee,
            license=self.national,
            date=date(2026, 5, 1),
            passed=False,
        )
        self.carl_exam = Examination.objects.create(
            candidate=self.carl.referee, license=self.regional, date=date(2026, 4, 1)
        )

    def ids(self, user, **params):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("examination-create"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [exam["id"] for exam in response.data["results"]]


class TestVisibility(ExaminationListTestCase):
    def test_superuser_sees_all_latest_first(self):
        self.assertEqual(
            self.ids(make_superuser()),
            [self.bert_exam.pk, self.carl_exam.pk, self.anna_exam.pk],
        )

    def test_a_page_holds_at_most_50_exams_and_links_the_next(self):
        Examination.objects.bulk_create(
            Examination(
                candidate=self.anna.referee,
                license=self.regional,
                date=date(2026, 1, 1),
            )
            for _ in range(50)
        )
        self.client.force_authenticate(make_superuser())
        url = reverse("examination-create")
        first = self.client.get(url, {"page_size": 500}).data
        self.assertEqual(len(first["results"]), 50)
        self.assertEqual(first["count"], 53)
        self.assertEqual(first["results"][0]["id"], self.bert_exam.pk)
        second = self.client.get(url, {"page": 2}).data
        self.assertEqual(len(second["results"]), 3)
        self.assertIsNone(second["next"])

    def test_staff_sees_all(self):
        staff = make_user("staff", is_staff=True)
        self.assertEqual(len(self.ids(staff)), 3)

    def test_region_admin_sees_the_exams_of_their_region(self):
        admin = member_of("admin1", "Region 1 Admin")
        self.assertEqual(self.ids(admin), [self.anna_exam.pk])

    def test_region_admin_sees_exams_at_their_events(self):
        competition = make_competition(
            make_event(), make_user("inv").referee, category_names=("Region 2",)
        )
        self.carl_exam.competition = competition
        self.carl_exam.save()
        admin = member_of("admin2", "Region 2 Admin")
        self.assertCountEqual(self.ids(admin), [self.bert_exam.pk, self.carl_exam.pk])

    def test_examiner_sees_the_exams_of_their_licenses(self):
        examiner = make_user("examiner")
        examiner.groups.add(self.regional.examiners)
        self.assertCountEqual(
            self.ids(examiner), [self.anna_exam.pk, self.carl_exam.pk]
        )

    def test_region_and_level_combine(self):
        admin = member_of("admin1", "Region 1 Admin")
        admin.groups.add(self.regional.examiners)
        self.assertCountEqual(self.ids(admin), [self.anna_exam.pk, self.carl_exam.pk])

    def test_others_may_not_list(self):
        self.client.force_authenticate(make_user("other"))
        response = self.client.get(reverse("examination-create"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_deleted_exams_are_hidden(self):
        self.bert_exam.soft_delete()
        self.assertNotIn(self.bert_exam.pk, self.ids(make_superuser()))

    def test_detail_follows_the_same_rules(self):
        admin = member_of("admin1", "Region 1 Admin")
        self.client.force_authenticate(admin)
        ok = self.client.get(reverse("examination-detail", args=[self.anna_exam.pk]))
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertEqual(ok.data["candidate_name"], "Anna Ames")
        self.assertEqual(ok.data["license_name"], "Regional")
        self.assertEqual(ok.data["chief_examiner_name"], "Carl Cox")
        hidden = self.client.get(
            reverse("examination-detail", args=[self.bert_exam.pk])
        )
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)

    def test_admins_cannot_change_or_delete(self):
        admin = member_of("admin1", "Region 1 Admin")
        self.client.force_authenticate(admin)
        url = reverse("examination-detail", args=[self.anna_exam.pk])
        self.assertEqual(
            self.client.patch(url, {"passed": False}).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Examination.objects.filter(pk=self.anna_exam.pk).exists())


class TestFilters(ExaminationListTestCase):
    def setUp(self):
        super().setUp()
        self.root = make_superuser()

    def test_result(self):
        self.assertEqual(self.ids(self.root, result="failed"), [self.bert_exam.pk])
        self.assertEqual(len(self.ids(self.root, result="passed")), 2)

    def test_license(self):
        self.assertEqual(
            self.ids(self.root, license=self.national.pk), [self.bert_exam.pk]
        )

    def test_dates(self):
        self.assertEqual(
            self.ids(self.root, date_after="2026-03-15", date_before="2026-04-15"),
            [self.carl_exam.pk],
        )

    def test_search_candidate_or_chief_examiner(self):
        self.assertEqual(self.ids(self.root, search="anna ames"), [self.anna_exam.pk])
        self.assertCountEqual(
            self.ids(self.root, search="cox"), [self.anna_exam.pk, self.carl_exam.pk]
        )

    def test_event(self):
        competition = make_competition(make_event(), make_user("inv").referee)
        self.bert_exam.competition = competition
        self.bert_exam.save()
        self.assertEqual(
            self.ids(self.root, event=competition.event_id), [self.bert_exam.pk]
        )

    def test_invalid_values(self):
        self.client.force_authenticate(self.root)
        url = reverse("examination-create")
        for params in ({"date_after": "x"}, {"result": "x"}, {"license": "a"}):
            with self.subTest(params=params):
                self.assertEqual(
                    self.client.get(url, params).status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_filters_do_not_widen_the_visible_exams(self):
        admin = member_of("admin1", "Region 1 Admin")
        self.assertEqual(self.ids(admin, result="failed"), [])


class TestCreateWithGrade(ExaminationListTestCase):
    def setUp(self):
        super().setUp()
        examiner = make_user("examiner")
        examiner.groups.add(self.regional.examiners)
        self.examiner = grant(examiner, "add_examination")

    def post(self, **data):
        self.client.force_authenticate(self.examiner)
        return self.client.post(
            reverse("examination-create"),
            {
                "candidate": self.anna.referee.pk,
                "license": self.regional.pk,
                "date": str(timezone.localdate() - timedelta(days=1)),
                **data,
            },
            format="json",
        )

    def test_a_new_grade_with_notes_is_created(self):
        response = self.post(
            new_grade="7.5", new_feedback_note="Well done", new_admin_note="Calm"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        grade = Grade.objects.get()
        self.assertIsNone(grade.event)
        self.assertEqual(grade.referee, self.anna.referee)
        self.assertEqual(str(grade.grade), "7.50")
        self.assertEqual(grade.feedback_note, "Well done")
        self.assertEqual(grade.admin_note, "Calm")
        self.assertEqual(grade.entered_by, self.examiner)
        exam = Examination.objects.get(pk=response.data["id"])
        self.assertEqual(exam.grade, grade)
        self.assertEqual(response.data["grade_value"], "7.50")

    def test_without_grade_none_is_created(self):
        self.assertEqual(self.post().status_code, status.HTTP_201_CREATED)
        self.assertFalse(Grade.objects.exists())

    def test_grade_out_of_range(self):
        response = self.post(new_grade="11")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Grade.objects.exists())

    def test_existing_and_new_grade_together(self):
        grade = Grade.objects.create(referee=self.anna.referee, grade=6)
        response = self.post(grade=grade.pk, new_grade="7")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_the_license_of_another_examiner_group_is_refused(self):
        response = self.post(license=self.national.pk, new_grade="7")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Grade.objects.exists())

    def test_event_links_its_competition_and_address(self):
        event = make_event(start=timezone.now() - timedelta(days=3))
        competition = make_competition(event, make_user("inv").referee)
        response = self.post(event=event.pk, date=str(timezone.localdate(event.start)))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        exam = Examination.objects.get(pk=response.data["id"])
        self.assertEqual(exam.competition, competition)
        self.assertEqual(exam.address, event.location.address)

    def test_given_address_wins_over_the_event_address(self):
        event = make_event(start=timezone.now() - timedelta(days=3))
        other = Address.objects.create(street="Elsewhere", city="Thun")
        response = self.post(event=event.pk, address=other.pk)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(Examination.objects.get(pk=response.data["id"]).address, other)

    def test_competition_of_another_event_is_refused(self):
        event = make_event(name="One", start=timezone.now() - timedelta(days=3))
        competition = make_competition(make_event(name="Two"), make_user("inv").referee)
        response = self.post(event=event.pk, competition=competition.pk)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_examiner_may_link_the_event(self):
        competition = make_competition(make_event(), make_user("inv").referee)
        response = self.post(competition=competition.pk)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["competition"], competition.pk)


class TestOptions(ExaminationListTestCase):
    def options(self, user):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("examination-options"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data

    def test_examiner_may_view_and_add(self):
        examiner = make_user("examiner")
        examiner.groups.add(self.regional.examiners)
        data = self.options(grant(examiner, "add_examination"))
        self.assertTrue(data["can_view"])
        self.assertTrue(data["can_add"])
        self.assertEqual(data["examinable_licenses"], [self.regional.pk])

    def test_region_admin_may_view_but_not_add(self):
        data = self.options(member_of("admin1", "Region 1 Admin"))
        self.assertTrue(data["can_view"])
        self.assertFalse(data["can_add"])
        self.assertEqual(data["examinable_licenses"], [])

    def test_others_may_do_neither(self):
        data = self.options(make_user("other"))
        self.assertFalse(data["can_view"])
        self.assertFalse(data["can_add"])


class TestEdit(ExaminationListTestCase):
    def setUp(self):
        super().setUp()
        examiner = make_user("examiner")
        examiner.groups.add(self.regional.examiners)
        self.examiner = grant(examiner, "add_examination")

    def patch(self, user, exam=None, **data):
        self.client.force_authenticate(user)
        return self.client.patch(
            reverse("examination-create"),
            {"id": (exam or self.anna_exam).pk, **data},
            format="json",
        )

    def test_examiner_changes_the_exam(self):
        response = self.patch(
            self.examiner,
            passed=False,
            date="2026-03-02",
            chief_examiner=None,
            new_grade="5",
            new_feedback_note="Again",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.anna_exam.refresh_from_db()
        self.assertFalse(self.anna_exam.passed)
        self.assertEqual(self.anna_exam.date, date(2026, 3, 2))
        self.assertIsNone(self.anna_exam.chief_examiner)
        self.assertEqual(str(self.anna_exam.grade.grade), "5.00")
        self.assertEqual(self.anna_exam.grade.feedback_note, "Again")

    def test_a_second_change_updates_the_same_grade(self):
        self.patch(self.examiner, new_grade="5")
        response = self.patch(self.examiner, new_grade="6.5")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(Grade.objects.count(), 1)
        self.anna_exam.refresh_from_db()
        self.assertEqual(str(self.anna_exam.grade.grade), "6.50")

    def test_the_grade_of_an_event_is_changed_too(self):
        event = make_event(start=timezone.now() - timedelta(days=3))
        competition = make_competition(event, make_user("inv").referee)
        Application.objects.create(
            user=self.anna.referee,
            competition=competition,
            status=Application.Status.PARTICIPATED,
        )
        self.anna_exam.grade = Grade.objects.create(
            referee=self.anna.referee, event=event, grade=7
        )
        self.anna_exam.save()
        response = self.patch(self.examiner, new_grade="3", new_admin_note="Checked")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        grade = Grade.objects.get()
        self.assertEqual(str(grade.grade), "3.00")
        self.assertEqual(grade.admin_note, "Checked")
        self.assertEqual(grade.event, event)
        self.assertEqual(grade.entered_by, self.examiner)

    def test_event_sets_competition_and_address(self):
        event = make_event(start=timezone.now() - timedelta(days=3))
        competition = make_competition(event, make_user("inv").referee)
        self.patch(self.examiner, event=event.pk)
        self.anna_exam.refresh_from_db()
        self.assertEqual(self.anna_exam.competition, competition)
        self.assertEqual(self.anna_exam.address, event.location.address)
        self.patch(self.examiner, event=None)
        self.anna_exam.refresh_from_db()
        self.assertIsNone(self.anna_exam.competition)

    def test_the_candidate_stays(self):
        response = self.patch(self.examiner, candidate=self.bert.referee.pk)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_not_to_a_license_of_another_group(self):
        response = self.patch(self.examiner, license=self.national.pk)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_not_for_the_exam_of_another_license(self):
        response = self.patch(self.examiner, exam=self.bert_exam, passed=True)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admins_and_others_may_not(self):
        for user in (member_of("admin1", "Region 1 Admin"), make_user("other")):
            with self.subTest(user=user.username):
                response = self.patch(user, passed=False)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_not_locked_after_the_edit_window(self):
        Examination.objects.filter(pk=self.anna_exam.pk).update(
            created=timezone.now() - timedelta(weeks=5)
        )
        for user in (self.examiner, make_superuser()):
            with self.subTest(user=user.username):
                response = self.patch(user, passed=False)
                self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_the_id_is_needed(self):
        self.client.force_authenticate(self.examiner)
        response = self.client.patch(reverse("examination-create"), {"passed": False})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_the_detail_view_does_not_change_exams(self):
        self.client.force_authenticate(self.examiner)
        url = reverse("examination-detail", args=[self.anna_exam.pk])
        response = self.client.patch(url, {"passed": False})
        self.assertIn(response.status_code, (403, 405))
        self.anna_exam.refresh_from_db()
        self.assertTrue(self.anna_exam.passed)

    def test_detail_tells_whether_the_user_may_edit(self):
        self.client.force_authenticate(self.examiner)
        url = reverse("examination-detail", args=[self.anna_exam.pk])
        self.assertTrue(self.client.get(url).data["can_edit"])
        self.client.force_authenticate(member_of("admin1", "Region 1 Admin"))
        self.assertFalse(self.client.get(url).data["can_edit"])
