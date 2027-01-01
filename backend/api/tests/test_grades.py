from datetime import date
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.db import connection
from django.forms.models import modelform_factory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Application
from competition.models import CompetitionCategory
from competition.models import Grade
from competition.models import InvitedReferee
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense

Status = Application.Status
Role = InvitedReferee.Role


def referee(username, first_name, last_name):
    return make_user(username, first_name=first_name, last_name=last_name).referee


class GradeTestCase(APITestCase):
    """
    A two day event that started yesterday, in the National category. Hanna
    is the head referee of the first day, Ben of the second; Anna, Cleo and
    Ben referee the first day, an exam candidate Eva too. Hanna and Ben are
    National observers, so they may grade.
    """

    def setUp(self):
        start = timezone.now() - timedelta(days=1)
        self.invitor = make_user("invitor")
        self.event = make_event("Swiss Open", start=start, end=start + timedelta(1))
        self.day1 = make_competition(self.event, self.invitor.referee, start=start)
        self.day2 = make_competition(
            self.event, self.invitor.referee, start=start + timedelta(days=1)
        )
        self.hanna = referee("hanna", "Hanna", "Head")
        self.anna = referee("anna", "Anna", "Arm")
        self.ben = referee("ben", "Ben", "Bein")
        self.cleo = referee("cleo", "Cleo", "Clinch")
        self.eva = referee("eva", "Eva", "Exam")
        self.invite(
            self.day1,
            (self.hanna, Role.HEAD_REFEREE),
            self.anna,
            self.ben,
            self.cleo,
            (self.eva, Role.EXAM_CANDIDATE),
        )
        self.invite(self.day2, (self.ben, Role.HEAD_REFEREE), self.anna)
        self.national = CompetitionCategory.objects.get(name="National")
        for head in (self.hanna, self.ben):
            head.user.groups.add(self.national.observers)
        self.staff = make_user("staff", is_staff=True)
        self.client.force_authenticate(self.hanna.user)

    def invite(self, competition, *referees):
        invitation = save_invitation(competition, referees, "Invitation")
        send_invitation(invitation, self.invitor, email=False)

    def application(self, referee, competition=None):
        return Application.objects.get(
            user=referee, competition=competition or self.day1
        )

    def url(self, competition=None, step="competition-attendance"):
        competition = competition or self.day1
        return reverse(step, args=[competition.pk])

    def entry(self, referee, attended=True, competition=None, **kwargs):
        """Build an entry for `put`.

        Args:
            referee: The referee the entry is about.
            attended: Whether the referee attended (True, False or None).
            competition: The competition of the entry.
            **kwargs: What to save in the grades step.

        Returns:
            The entry.
        """
        return {
            "application": self.application(referee, competition).pk,
            "attended": attended,
            **kwargs,
        }

    def attend(self, *pairs, add=(), competition=None):
        """Step 1: the attendance of (referee, choice) pairs."""
        data = {
            "referees": [
                {
                    "application": self.application(referee, competition).pk,
                    "attendance": choice,
                }
                for referee, choice in pairs
            ],
            "add": [referee.pk for referee in add],
        }
        return self.client.put(self.url(competition), data, format="json")

    def save_grades(self, *entries, competition=None):
        """Step 2: the grades, notes and exams of the entries."""
        competition = competition or self.day1
        return self.client.post(
            reverse("grade-list"),
            {"competition": competition.pk, "referees": list(entries)},
            format="json",
        )

    def put(self, *entries, competition=None):
        """Send both steps in a row.

        First the attendance of the entries, then the grades of those with a
        grade or notes.

        Args:
            competition: The competition to send to.
            *entries: The entries, as built by `entry`.

        Returns:
            The last response.
        """
        choices = {True: "attended", False: "no_show", None: None}
        attendance = [
            {"application": e["application"], "attendance": choices[e["attended"]]}
            for e in entries
        ]
        response = self.client.put(
            self.url(competition), {"referees": attendance}, format="json"
        )
        graded = [
            {k: v for k, v in e.items() if k != "attended"}
            for e in entries
            if {"grade", "feedback_note", "admin_note", "exam"} & e.keys()
        ]
        if response.status_code != status.HTTP_200_OK or not graded:
            return response
        return self.save_grades(*graded, competition=competition)

    def grade(self, referee, value="8.50", **kwargs):
        return Grade.objects.create(
            event=self.event,
            referee=referee,
            grade=Decimal(value),
            entered_by=self.hanna.user,
            **kwargs,
        )


class TestAttendanceAccess(GradeTestCase):
    def test_head_referee_sees_the_invited_referees(self):
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [row["name"] for row in response.data["referees"]]
        # In alphabetical order by surname, the head referee among them.
        self.assertEqual(
            names, ["Anna Arm", "Ben Bein", "Cleo Clinch", "Eva Exam", "Hanna Head"]
        )
        self.assertEqual(response.data["competition"]["days"], 2)

    def test_staff_may_confirm_attendance(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(self.url()).status_code, status.HTTP_200_OK)

    def test_head_referee_of_another_day_may(self):
        self.client.force_authenticate(self.ben.user)
        self.assertEqual(self.client.get(self.url()).status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.attend((self.anna, "attended")).status_code, status.HTTP_200_OK
        )

    def test_category_admin_may(self):
        admin = make_user("admin")
        admin.groups.add(self.national.admins)
        self.client.force_authenticate(admin)
        self.assertEqual(self.client.get(self.url()).status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.attend((self.anna, "attended")).status_code, status.HTTP_200_OK
        )

    def test_others_may_not(self):
        for user in (self.anna.user, self.invitor):
            self.client.force_authenticate(user)
            self.assertEqual(
                self.client.get(self.url()).status_code, status.HTTP_403_FORBIDDEN
            )
            self.assertEqual(
                self.put(self.entry(self.anna)).status_code,
                status.HTTP_403_FORBIDDEN,
            )

    def test_not_before_the_competition_started(self):
        self.day2.start = timezone.now() + timedelta(hours=1)
        self.day2.save()
        self.client.force_authenticate(self.ben.user)
        self.assertEqual(
            self.client.get(self.url(self.day2)).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_competition_flag(self):
        event = self.client.get(reverse("event-detail", args=[self.event.pk])).data
        flags = {c["id"]: c["can_confirm_attendance"] for c in event["competitions"]}
        # Hanna heads the event, so she confirms both days.
        self.assertEqual(flags, {self.day1.pk: True, self.day2.pk: True})
        self.client.force_authenticate(self.anna.user)
        event = self.client.get(reverse("event-detail", args=[self.event.pk])).data
        self.assertFalse(
            any(c["can_confirm_attendance"] for c in event["competitions"])
        )


class TestConfirmAttendance(GradeTestCase):
    def test_sets_the_status(self):
        response = self.put(
            self.entry(self.anna), self.entry(self.cleo, attended=False)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.application(self.anna).status, Status.PARTICIPATED)
        self.assertEqual(self.application(self.cleo).status, Status.NOSHOW)
        self.assertEqual(self.application(self.ben).status, Status.INVITED)

    def test_only_three_choices(self):
        for choice in (None, "invited", "maybe"):
            response = self.attend((self.anna, choice))
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, choice)
        self.assertEqual(self.application(self.anna).status, Status.INVITED)

    def test_only_invited_referees(self):
        response = self.put(self.entry(self.anna, competition=self.day2))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class TestEnterGrades(GradeTestCase):
    def test_head_referee_enters_a_grade(self):
        response = self.put(
            self.entry(self.anna, grade="8.75", feedback_note="Well done.")
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        grade = Grade.objects.get(referee=self.anna)
        self.assertEqual(grade.grade, Decimal("8.75"))
        self.assertEqual(grade.event, self.event)
        self.assertEqual(grade.entered_by, self.hanna.user)
        self.assertEqual(grade.feedback_note, "Well done.")
        row = next(r for r in response.data["referees"] if r["name"] == "Anna Arm")
        self.assertEqual(row["grade"]["entered_by_name"], "Hanna Head")

    def test_not_every_referee_needs_a_grade(self):
        response = self.put(self.entry(self.anna), self.entry(self.cleo, grade=None))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Grade.objects.exists())

    def test_grade_range_and_decimals(self):
        for value in ("0.99", "10.01", "8.123", "abc"):
            response = self.put(self.entry(self.anna, grade=value))
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, value)
        for value in ("1", "10", "7.5"):
            response = self.put(self.entry(self.anna, grade=value))
            self.assertEqual(response.status_code, status.HTTP_200_OK, value)

    def test_only_referees_who_attended(self):
        response = self.put(self.entry(self.cleo, attended=False, grade="7"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Cleo Clinch", str(response.data))
        self.assertFalse(Grade.objects.exists())

    def test_nothing_is_saved_when_one_grade_fails(self):
        self.attend((self.anna, "attended"), (self.cleo, "no_show"))
        response = self.save_grades(
            {"application": self.application(self.anna).pk, "grade": "8"},
            {"application": self.application(self.cleo).pk, "grade": "7"},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Grade.objects.exists())

    def test_one_grade_for_a_multi_day_event(self):
        self.put(self.entry(self.anna, grade="8"))
        self.client.force_authenticate(self.ben.user)
        response = self.put(
            self.entry(self.anna, competition=self.day2, grade="9"),
            competition=self.day2,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        grade = Grade.objects.get(referee=self.anna)
        self.assertEqual(grade.grade, Decimal("9"))
        self.assertEqual(grade.entered_by, self.ben.user)

    def test_attended_another_day(self):
        self.put(self.entry(self.anna, grade="8"))
        self.client.force_authenticate(self.ben.user)
        # Missing the second day keeps the grade of the event.
        response = self.put(
            self.entry(self.anna, competition=self.day2, attended=False),
            competition=self.day2,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        row = next(r for r in response.data["referees"] if r["name"] == "Anna Arm")
        self.assertTrue(row["attended_other_day"])
        self.assertEqual(Grade.objects.get(referee=self.anna).grade, 8)

    def test_no_show_loses_the_grade(self):
        self.put(self.entry(self.anna, grade="8"))
        response = self.attend((self.anna, "no_show"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["removed_grades"], ["Anna Arm"])
        self.assertFalse(Grade.objects.exists())

    def test_exam_candidates_are_graded_like_everyone(self):
        response = self.put(self.entry(self.eva, grade="7.5"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(Grade.objects.get().referee, self.eva)

    def test_nobody_grades_themselves(self):
        response = self.put(self.entry(self.hanna, grade="10"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Grade.objects.exists())

    def test_staff_enters_grades(self):
        self.client.force_authenticate(self.staff)
        response = self.put(self.entry(self.hanna, grade="9.25"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(Grade.objects.get().entered_by, self.staff)

    def test_unchanged_grade_keeps_who_entered_it(self):
        self.put(self.entry(self.anna, grade="8"))
        self.client.force_authenticate(self.staff)
        self.put(self.entry(self.anna, grade="8.00", admin_note="Check again."))
        grade = Grade.objects.get()
        self.assertEqual(grade.entered_by, self.hanna.user)
        self.assertEqual(grade.admin_note, "Check again.")

    def test_head_referee_writes_the_admin_note(self):
        response = self.put(self.entry(self.anna, grade="8", admin_note="Ask Anna"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(Grade.objects.get().admin_note, "Ask Anna")
        self.assertTrue(response.data["can_edit_admin_note"])


class TestWhoGrades(GradeTestCase):
    """
    Observers in the invitation sent last enter grades; admins and head
    referees confirm the attendance, and grade only if they observe one of
    the event's categories too.
    """

    def setUp(self):
        super().setUp()
        self.oscar = referee("oscar", "Oscar", "Observer")
        self.oscar.user.groups.add(self.national.observers)
        self.invite_day1((self.oscar, Role.OBSERVER))
        # Hanna confirms the attendance of the first day.
        self.attend((self.anna, "attended"), (self.cleo, "attended"))

    def invite_day1(self, *extra):
        self.invite(
            self.day1,
            (self.hanna, Role.HEAD_REFEREE),
            self.anna,
            self.ben,
            self.cleo,
            (self.eva, Role.EXAM_CANDIDATE),
            *extra,
        )

    def as_user(self, user):
        self.client.force_authenticate(user)

    def test_observer_enters_grades(self):
        self.as_user(self.oscar.user)
        response = self.save_grades(
            self.entry(self.anna, grade="8", feedback_note="Ok")
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        grade = Grade.objects.get()
        self.assertEqual(grade.entered_by, self.oscar.user)
        self.assertEqual(grade.feedback_note, "Ok")

    def test_observer_reads_but_does_not_confirm_the_attendance(self):
        self.as_user(self.oscar.user)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["can_confirm_attendance"])
        self.assertFalse(response.data["can_edit_admin_note"])
        self.assertTrue(response.data["can_enter_grades"])
        rows = {row["name"]: row for row in response.data["referees"]}
        self.assertTrue(rows["Anna Arm"]["can_grade"])
        self.assertFalse(rows["Oscar Observer"]["can_grade"])
        response = self.attend((self.anna, "no_show"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.application(self.anna).status, Status.PARTICIPATED)

    def test_observer_does_not_write_the_admin_note(self):
        self.as_user(self.oscar.user)
        response = self.save_grades(self.entry(self.anna, admin_note="x"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_observer_of_one_day_grades_referees_of_every_day(self):
        self.as_user(self.ben.user)
        self.attend((self.anna, "attended"), competition=self.day2)
        self.as_user(self.oscar.user)
        response = self.save_grades(
            self.entry(self.anna, competition=self.day2, grade="9"),
            competition=self.day2,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_observer_changes_the_grade_and_reads_the_feedback(self):
        self.save_grades(self.entry(self.anna, grade="8", feedback_note="Ok"))
        grade = Grade.objects.get()
        self.as_user(self.oscar.user)
        url = reverse("grade-detail", args=[grade.pk])
        response = self.client.get(url)
        self.assertEqual(response.data["feedback_note"], "Ok")
        self.assertTrue(response.data["can_edit_grade"])
        self.assertNotIn("admin_note", response.data)
        response = self.client.patch(url, {"grade": "7"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_observer_keeps_grading_after_leaving_the_group(self):
        self.oscar.user.groups.remove(self.national.observers)
        self.as_user(self.oscar.user)
        response = self.save_grades(self.entry(self.anna, grade="8"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_observer_left_out_of_a_new_invitation_no_longer_grades(self):
        self.invite_day1()
        self.as_user(self.oscar.user)
        self.assertEqual(
            self.client.get(self.url()).status_code, status.HTTP_403_FORBIDDEN
        )

    def test_category_observer_who_was_not_invited_does_not_grade(self):
        observer = make_user("watcher")
        observer.groups.add(self.national.observers)
        self.as_user(observer)
        self.assertEqual(
            self.client.get(self.url()).status_code, status.HTTP_403_FORBIDDEN
        )

    def test_head_referee_without_observer_role_does_not_grade(self):
        self.hanna.user.groups.remove(self.national.observers)
        response = self.client.get(self.url())
        self.assertTrue(response.data["can_confirm_attendance"])
        self.assertFalse(response.data["can_enter_grades"])
        response = self.save_grades(self.entry(self.anna, grade="8"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Grade.objects.exists())
        # The attendance and the admin note are still hers.
        response = self.save_grades(self.entry(self.anna, admin_note="Ask Anna"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(Grade.objects.get().admin_note, "Ask Anna")
        response = self.attend((self.anna, "attended"), (self.cleo, "no_show"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_observer_role_of_another_category_is_not_enough(self):
        self.hanna.user.groups.remove(self.national.observers)
        region = CompetitionCategory.objects.get(name="Region 1")
        self.hanna.user.groups.add(region.observers)
        response = self.save_grades(self.entry(self.anna, grade="8"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_observer_group_needs_the_grade_permission(self):
        self.national.observers.permissions.remove(
            *self.national.observers.permissions.filter(codename="change_grade")
        )
        self.as_user(User.objects.get(pk=self.hanna.user.pk))
        response = self.save_grades(self.entry(self.anna, grade="8"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_category_admin_grades_only_as_an_observer(self):
        admin = make_user("admin")
        admin.groups.add(self.national.admins)
        self.as_user(admin)
        response = self.save_grades(self.entry(self.anna, grade="8"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        admin.groups.add(self.national.observers)
        # A fresh user object: Django caches the permissions on it.
        self.as_user(User.objects.get(pk=admin.pk))
        response = self.save_grades(self.entry(self.anna, grade="8"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_competition_flags(self):
        self.as_user(self.oscar.user)
        event = self.client.get(reverse("event-detail", args=[self.event.pk])).data
        for competition in event["competitions"]:
            self.assertFalse(competition["can_confirm_attendance"])
            self.assertTrue(competition["can_enter_grades"])
            self.assertTrue(competition["invitation_sent"])


class TestGradeVisibility(GradeTestCase):
    def setUp(self):
        super().setUp()
        self.put(self.entry(self.anna), self.entry(self.cleo))
        self.anna_grade = self.grade(
            self.anna,
            admin_note="Admin only",
            feedback_note="Feedback",
            personal_note="Mine",
        )
        self.category_admin = make_user("admin")
        self.category_admin.groups.add(
            CompetitionCategory.objects.get(name="National").admins
        )

    def read(self, user):
        """The grade through the admin endpoint, as those who manage it see it."""
        self.client.force_authenticate(user)
        response = self.client.get(reverse("grade-detail", args=[self.anna_grade.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        grade = response.data
        self.assertEqual(grade["grade"], "8.50")
        self.assertEqual(grade["entered_by_name"], "Hanna Head")
        return grade

    def test_anyone_reads_the_grade_with_minimal_fields(self):
        self.client.force_authenticate(self.cleo.user)
        minimal = {
            "id",
            "event",
            "event_name",
            "event_start",
            "referee",
            "referee_name",
            "grade",
        }
        response = self.client.get(reverse("grade-list"), {"event": self.event.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        (grade,) = response.data["results"]
        self.assertEqual(grade["grade"], "8.50")
        self.assertEqual(grade["referee_name"], self.anna.name)
        self.assertEqual(set(grade), minimal)
        response = self.client.get(reverse("grade-detail", args=[self.anna_grade.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(set(response.data), minimal)

    def test_only_those_who_manage_the_grade_may_change_it(self):
        self.client.force_authenticate(self.cleo.user)
        url = reverse("grade-detail", args=[self.anna_grade.pk])
        response = self.client.patch(url, {"grade": "1"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_referee_sees_feedback_and_personal_note(self):
        self.client.force_authenticate(self.anna.user)
        (grade,) = self.client.get(reverse("grades-user")).data
        self.assertEqual(grade["feedback_note"], "Feedback")
        self.assertEqual(grade["personal_note"], "Mine")
        self.assertNotIn("admin_note", grade)
        self.assertTrue(grade["can_edit_personal_note"])
        self.assertFalse(grade["can_edit_grade"])

    def test_head_referee_sees_feedback_and_admin_note(self):
        for user in (self.hanna.user, self.ben.user):
            grade = self.read(user)
            self.assertEqual(grade["feedback_note"], "Feedback")
            self.assertEqual(grade["admin_note"], "Admin only")
            self.assertTrue(grade["can_edit_admin_note"])
            self.assertNotIn("personal_note", grade)

    def test_staff_sees_admin_note_and_feedback(self):
        grade = self.read(self.staff)
        self.assertEqual(grade["admin_note"], "Admin only")
        self.assertEqual(grade["feedback_note"], "Feedback")
        self.assertNotIn("personal_note", grade)

    def test_category_admin_sees_admin_note_and_feedback(self):
        grade = self.read(self.category_admin)
        self.assertEqual(grade["admin_note"], "Admin only")
        self.assertEqual(grade["feedback_note"], "Feedback")
        self.assertTrue(grade["can_edit_admin_note"])
        self.assertFalse(grade["can_edit_grade"])
        self.assertNotIn("personal_note", grade)

    def test_own_grades(self):
        self.client.force_authenticate(self.anna.user)
        response = self.client.get(reverse("grades-user"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        (grade,) = response.data
        self.assertEqual(grade["event_name"], "Swiss Open")
        self.assertEqual(grade["personal_note"], "Mine")

    def test_requires_login(self):
        self.client.force_authenticate(None)
        for name in ("grade-list", "grades-user"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class TestChangeGrade(GradeTestCase):
    def setUp(self):
        super().setUp()
        self.put(self.entry(self.anna), self.entry(self.cleo))
        self.anna_grade = self.grade(self.anna)
        self.category_admin = make_user("admin")
        self.category_admin.groups.add(
            CompetitionCategory.objects.get(name="National").admins
        )

    def patch(self, user, **data):
        self.client.force_authenticate(user)
        return self.client.patch(
            reverse("grade-detail", args=[self.anna_grade.pk]), data, format="json"
        )

    def patch_own(self, user, **data):
        self.client.force_authenticate(user)
        return self.client.patch(
            reverse("grades-user-note", args=[self.anna_grade.pk]), data, format="json"
        )

    def test_referee_edits_only_the_personal_note(self):
        response = self.patch_own(self.anna.user, personal_note="Work on footwork")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["personal_note"], "Work on footwork")
        for field, value in (
            ("grade", "10"),
            ("feedback_note", "x"),
            ("admin_note", "x"),
        ):
            response = self.patch_own(self.anna.user, **{field: value})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, field)
            # The admin endpoint is not for the graded referee.
            response = self.patch(self.anna.user, **{field: value})
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, field)

    def test_others_cannot_use_the_own_endpoint(self):
        response = self.patch_own(self.cleo.user, personal_note="x")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_nobody_else_edits_the_personal_note(self):
        for user in (self.hanna.user, self.staff, self.category_admin):
            response = self.patch(user, personal_note="x")
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_other_referees_change_nothing(self):
        response = self.patch(self.cleo.user, grade="1")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.cleo.user)
        response = self.client.delete(
            reverse("grade-detail", args=[self.anna_grade.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_head_referee_changes_grade_and_feedback(self):
        response = self.patch(self.ben.user, grade="9.5", feedback_note="Great")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.anna_grade.refresh_from_db()
        self.assertEqual(self.anna_grade.grade, Decimal("9.5"))
        self.assertEqual(self.anna_grade.entered_by, self.ben.user)

    def test_grade_range(self):
        response = self.patch(self.hanna.user, grade="11")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_note_for_admins_head_referees_and_staff(self):
        for user in (self.category_admin, self.staff, self.hanna.user, self.ben.user):
            response = self.patch(user, admin_note="Noted")
            self.assertEqual(response.status_code, status.HTTP_200_OK)
        for user in (self.cleo.user, self.anna.user):
            response = self.patch(user, admin_note="x")
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_category_admin_only_reads_the_feedback(self):
        for field, value in (("grade", "5"), ("feedback_note", "x")):
            response = self.patch(self.category_admin, **{field: value})
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, field)

    def test_deleting_takes_the_delete_permission(self):
        url = reverse("grade-detail", args=[self.anna_grade.pk])
        for user in (self.staff, self.hanna.user):
            self.client.force_authenticate(user)
            response = self.client.delete(url)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(grant(self.staff, "delete_grade"))
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        # Only marked deleted.
        self.assertFalse(Grade.objects.exists())
        self.assertTrue(Grade.all_objects.get().deleted)


class TestExamGrade(GradeTestCase):
    """Exams link to a grade instead of holding a number."""

    def setUp(self):
        super().setUp()
        self.regional = RefereeLicense.objects.get(name="Regional")
        self.regional.examiners = Group.objects.create(name="Regional examiners")
        self.regional.save()
        examiner = make_user("examiner")
        examiner.groups.add(self.regional.examiners)
        self.examiner = grant(examiner, "add_examination")
        self.exam_day = timezone.localdate(self.event.start)

    def create_exam(self, day=None, **data):
        self.client.force_authenticate(self.examiner)
        return self.client.post(
            reverse("examination-create"),
            {
                "candidate": self.eva.pk,
                "license": self.regional.pk,
                "date": str(day or self.exam_day),
                **data,
            },
            format="json",
        )

    def grade_eva(self):
        self.client.force_authenticate(self.hanna.user)
        self.put(self.entry(self.eva, grade="7.5"))
        return Grade.objects.get(referee=self.eva)

    def test_exam_has_no_grade_by_default(self):
        self.grade_eva()
        response = self.create_exam()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIsNone(Examination.objects.get().grade)
        self.assertIsNone(response.data["grade"])
        self.assertIsNone(response.data["grade_value"])

    def test_exam_at_the_event_links_its_grade(self):
        grade = self.grade_eva()
        response = self.create_exam(grade=grade.pk)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(Examination.objects.get().grade, grade)
        self.assertEqual(response.data["grade_value"], "7.50")
        self.assertEqual(Grade.objects.count(), 1)

    def test_exam_links_a_grade_of_the_candidate_only(self):
        grade = self.grade_eva()
        response = self.create_exam(day=date(2000, 1, 1), grade=grade.pk)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(Examination.objects.get().grade, grade)
        anna = self.grade(self.anna)
        response = self.create_exam(grade=anna.pk)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_grade_value_is_read_only(self):
        response = self.create_exam(grade_value="6")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIsNone(Examination.objects.get().grade)
        self.assertFalse(Grade.objects.exists())

    def test_exam_on_another_day_may_link_the_grade(self):
        grade = self.grade_eva()
        response = self.create_exam(day=date(2000, 1, 1), grade=grade.pk)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_grade_outside_an_event_is_for_examiners_and_staff(self):
        grade = self.grade_eva()
        self.create_exam(grade=grade.pk)
        Grade.objects.filter(pk=grade.pk).update(event=None)
        url = reverse("grade-detail", args=[grade.pk])
        for user, expected in (
            (self.examiner, status.HTTP_200_OK),
            (self.staff, status.HTTP_200_OK),
            (self.hanna.user, status.HTTP_403_FORBIDDEN),
            (self.eva.user, status.HTTP_403_FORBIDDEN),
        ):
            self.client.force_authenticate(user)
            response = self.client.patch(url, {"grade": "7"}, format="json")
            self.assertEqual(response.status_code, expected, user)

    def test_grade_lists_its_exams(self):
        self.create_exam(grade=self.grade_eva().pk)
        self.client.force_authenticate(self.eva.user)
        (grade,) = self.client.get(reverse("grades-user")).data
        (exam,) = grade["examinations"]
        self.assertEqual(exam["license_name"], "Regional")

    def test_own_examinations_show_the_grade(self):
        self.create_exam(grade=self.grade_eva().pk)
        self.client.force_authenticate(self.eva.user)
        (exam,) = self.client.get(reverse("examinations-user")).data
        self.assertEqual(exam["grade_value"], "7.50")


class TestAttendanceStep(GradeTestCase):
    """Step 1: attended, no show, cancelled and referees added on the day."""

    def test_mark_all_as_attended(self):
        everyone = (self.anna, self.ben, self.cleo, self.eva, self.hanna)
        response = self.attend(*[(r, "attended") for r in everyone])
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        for r in everyone:
            self.assertEqual(self.application(r).status, Status.PARTICIPATED)

    def test_cancel_an_invitation(self):
        response = self.attend((self.cleo, "cancelled"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.application(self.cleo).status, Status.CANCELLED)
        row = next(r for r in response.data["referees"] if r["name"] == "Cleo Clinch")
        self.assertEqual(row["attendance"], "cancelled")

    def test_add_a_referee_who_was_not_invited(self):
        dora = referee("dora", "Dora", "Dan")
        response = self.attend(add=[dora])
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.application(dora).status, Status.PARTICIPATED)
        row = next(r for r in response.data["referees"] if r["name"] == "Dora Dan")
        self.assertFalse(row["invited"])
        self.assertEqual(row["role"], "referee")
        # Listed by surname between Bein and Clinch.
        names = [r["name"] for r in response.data["referees"]]
        self.assertEqual(names.index("Dora Dan"), names.index("Cleo Clinch") + 1)

    def test_add_a_referee_who_applied(self):
        dora = referee("dora", "Dora", "Dan")
        Application.objects.create(
            user=dora, competition=self.day1, status=Status.DECLINED
        )
        self.attend(add=[dora])
        self.assertEqual(self.application(dora).status, Status.PARTICIPATED)

    def test_added_referee_leaves_the_list_once_cancelled(self):
        dora = referee("dora", "Dora", "Dan")
        self.attend(add=[dora])
        response = self.attend((dora, "cancelled"))
        names = [r["name"] for r in response.data["referees"]]
        self.assertNotIn("Dora Dan", names)

    def test_listed_referee_is_not_added_twice(self):
        response = self.attend(add=[self.anna])
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_choice(self):
        response = self.client.put(
            self.url(),
            {"referees": [{"application": 0, "attendance": "maybe"}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_others_may_not_add_referees(self):
        self.client.force_authenticate(self.anna.user)
        response = self.attend(add=[referee("dora", "Dora", "Dan")])
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class TestExamResults(GradeTestCase):
    """Step 2: exam candidates get an exam result linked to their grade."""

    def setUp(self):
        super().setUp()
        self.regional = RefereeLicense.objects.get(name="Regional")
        self.national_b = RefereeLicense.objects.get(name="National B")
        # Hanna examines Regional only.
        self.regional.examiners = Group.objects.create(name="Regional examiners")
        self.regional.save()
        self.hanna.user.groups.add(self.regional.examiners)
        self.attend((self.eva, "attended"), (self.anna, "attended"))

    def exam_entry(self, referee=None, **exam):
        referee = referee or self.eva
        return {
            "application": self.application(referee).pk,
            "grade": "7.5",
            "exam": {"license": self.regional.pk, "passed": True, **exam},
        }

    def test_records_the_exam_with_the_grade(self):
        response = self.save_grades(self.exam_entry())
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exam = Examination.objects.get()
        self.assertEqual(exam.candidate, self.eva)
        self.assertEqual(exam.competition, self.day1)
        self.assertEqual(exam.license, self.regional)
        self.assertTrue(exam.passed)
        self.assertEqual(exam.date, timezone.localdate(self.day1.start))
        self.assertEqual(exam.grade, Grade.objects.get(referee=self.eva))
        self.assertEqual(exam.chief_examiner, self.hanna)
        row = next(r for r in response.data["referees"] if r["name"] == "Eva Exam")
        self.assertEqual(row["exam"]["license_name"], "Regional")

    def test_changes_and_removes_the_exam(self):
        self.save_grades(self.exam_entry())
        self.save_grades(self.exam_entry(passed=False))
        self.assertFalse(Examination.objects.get().passed)
        entry = self.exam_entry()
        entry["exam"] = None
        self.save_grades(entry)
        self.assertFalse(Examination.objects.exists())

    def test_exam_without_grade(self):
        entry = self.exam_entry()
        entry["grade"] = None
        response = self.save_grades(entry)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIsNone(Examination.objects.get().grade)

    def test_only_for_exam_candidates(self):
        response = self.save_grades(self.exam_entry(self.anna))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Examination.objects.exists())

    def test_no_show_loses_the_exam(self):
        self.save_grades(self.exam_entry())
        response = self.attend((self.eva, "no_show"))
        self.assertEqual(response.data["removed_grades"], ["Eva Exam"])
        self.assertFalse(Examination.objects.exists())
        self.assertFalse(Grade.objects.filter(referee=self.eva).exists())

    def test_only_examiners_of_the_license(self):
        response = self.save_grades(self.exam_entry(license=self.national_b.pk))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("National B", str(response.data))
        self.assertFalse(Examination.objects.exists())
        # Staff members aren't examiners by being staff.
        self.client.force_authenticate(self.staff)
        response = self.save_grades(self.exam_entry())
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Grade.objects.filter(referee=self.eva).exists())

    def test_others_may_not_change_or_remove_the_exam(self):
        self.save_grades(self.exam_entry())
        self.client.force_authenticate(self.staff)
        for change in ({"passed": False}, {"license": self.national_b.pk}):
            response = self.save_grades(self.exam_entry(**change))
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, change)
        entry = self.exam_entry()
        entry["exam"] = None
        self.assertEqual(
            self.save_grades(entry).status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertTrue(Examination.objects.get().passed)

    def test_others_may_grade_and_resend_the_exam_unchanged(self):
        self.save_grades(self.exam_entry())
        self.client.force_authenticate(self.staff)
        response = self.save_grades(self.exam_entry())
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        # A grade without the exam keeps the exam linked to it.
        entry = self.exam_entry()
        del entry["exam"]
        entry["grade"] = None
        self.save_grades(entry)
        self.assertIsNone(Examination.objects.get().grade)
        entry["grade"] = "9"
        self.save_grades(entry)
        self.assertEqual(Examination.objects.get().grade.grade, 9)

    def test_nobody_records_their_own_exam(self):
        self.eva.user.groups.add(self.regional.examiners)
        self.client.force_authenticate(self.eva.user)
        response = self.save_grades(self.exam_entry())
        self.assertIn(response.status_code, (400, 403))
        self.assertFalse(Examination.objects.exists())

    def test_lists_the_licenses_the_user_examines(self):
        response = self.client.get(self.url())
        self.assertEqual(response.data["examinable_licenses"], [self.regional.pk])

    def test_exam_notes_are_those_of_the_grade(self):
        entry = self.exam_entry()
        entry["grade"] = None
        entry["feedback_note"] = "Well done"
        response = self.save_grades(entry)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        grade = Examination.objects.get().grade
        self.assertIsNone(grade.grade)
        self.assertEqual(grade.feedback_note, "Well done")


class TestNextLicense(GradeTestCase):
    """Exam candidates take the next higher license by default."""

    def next_license(self):
        rows = self.client.get(self.url()).data["referees"]
        return next(r for r in rows if r["name"] == "Eva Exam")["next_license"]

    def passed(self, name, passed=True):
        Examination.objects.create(
            candidate=self.eva,
            license=RefereeLicense.objects.get(name=name),
            date=date(2020, 1, 1),
            passed=passed,
        )

    def test_lowest_license_without_one(self):
        self.assertEqual(
            self.next_license(), RefereeLicense.objects.get(name="Regional").pk
        )

    def test_next_higher_license(self):
        self.passed("Regional")
        self.passed("National B")
        self.passed("National A", passed=False)
        self.assertEqual(
            self.next_license(), RefereeLicense.objects.get(name="National A").pk
        )

    def test_highest_license_stays(self):
        self.passed("IJF Intercontinental")
        self.assertEqual(
            self.next_license(),
            RefereeLicense.objects.get(name="IJF Intercontinental").pk,
        )

    def test_only_for_exam_candidates(self):
        rows = self.client.get(self.url()).data["referees"]
        self.assertIsNone(
            next(r for r in rows if r["name"] == "Anna Arm")["next_license"]
        )


class TestGradeWithoutValue(GradeTestCase):
    """A grade may hold only notes, without a value."""

    def setUp(self):
        super().setUp()
        self.attend((self.anna, "attended"))

    def entry(self, **data):
        return {"application": self.application(self.anna).pk, **data}

    def test_notes_without_a_value(self):
        response = self.save_grades(self.entry(grade=None, feedback_note="Keep going"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        grade = Grade.objects.get()
        self.assertIsNone(grade.grade)
        self.assertEqual(grade.feedback_note, "Keep going")
        self.assertEqual(grade.entered_by, self.hanna.user)
        row = next(r for r in response.data["referees"] if r["name"] == "Anna Arm")
        self.assertIsNone(row["grade"]["grade"])

    def test_no_value_and_no_notes_removes_the_grade(self):
        self.save_grades(self.entry(grade="8", feedback_note="Good"))
        self.save_grades(self.entry(grade=None, feedback_note=""))
        self.assertFalse(Grade.objects.exists())

    def test_removing_the_value_keeps_the_notes(self):
        self.save_grades(self.entry(grade="8", feedback_note="Good"))
        self.save_grades(self.entry(grade=None))
        grade = Grade.objects.get()
        self.assertIsNone(grade.grade)
        self.assertEqual(grade.feedback_note, "Good")

    def test_personal_note_keeps_the_grade(self):
        self.save_grades(self.entry(grade="8"))
        Grade.objects.update(personal_note="Mine")
        self.save_grades(self.entry(grade=None))
        self.assertEqual(Grade.objects.get().personal_note, "Mine")

    def test_patch_the_value_to_null(self):
        grade = self.grade(self.anna)
        response = self.client.patch(
            reverse("grade-detail", args=[grade.pk]), {"grade": None}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        grade.refresh_from_db()
        self.assertIsNone(grade.grade)

    def test_value_still_in_range(self):
        response = self.save_grades(self.entry(grade="0.5"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class TestExamGradeNeedsAttendance(GradeTestCase):
    """A grade entered with an exam at an event takes attendance."""

    def setUp(self):
        super().setUp()
        self.regional = RefereeLicense.objects.get(name="Regional")
        self.regional.examiners = Group.objects.create(name="Regional examiners")
        self.regional.save()
        examiner = make_user("examiner")
        examiner.groups.add(self.regional.examiners, self.national.admins)
        self.examiner = grant(examiner, "add_examination")

    def create_exam(self, **data):
        self.client.force_authenticate(self.examiner)
        return self.client.post(
            reverse("examination-create"),
            {
                "candidate": self.eva.pk,
                "license": self.regional.pk,
                "date": str(timezone.localdate(self.event.start)),
                "event": self.event.pk,
                **data,
            },
            format="json",
        )

    def change_exam(self, exam, **data):
        self.client.force_authenticate(self.examiner)
        return self.client.patch(
            reverse("examination-create"), {"id": exam.pk, **data}, format="json"
        )

    def later_day(self):
        return make_competition(
            self.event,
            self.invitor.referee,
            start=timezone.now() + timedelta(days=1),
        )

    def test_grade_without_attendance_is_refused_with_the_days(self):
        self.later_day()

        response = self.create_exam(new_grade="7")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "attendance_required")
        # Not the day that has yet to start.
        self.assertEqual(
            [d["id"] for d in response.data["days"]], [self.day1.pk, self.day2.pk]
        )
        self.assertFalse(Grade.objects.exists())
        self.assertFalse(Examination.objects.exists())

    def test_the_chosen_day_is_recorded_with_the_event_grade(self):
        response = self.create_exam(new_grade="7", attended_competition=self.day1.pk)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(self.application(self.eva).status, Status.PARTICIPATED)
        grade = Grade.objects.get()
        self.assertEqual(
            (grade.event, grade.referee, grade.grade, grade.entered_by),
            (self.event, self.eva, Decimal(7), self.examiner),
        )
        self.assertEqual(Examination.objects.get().grade, grade)

    def test_a_day_without_application_is_added(self):
        Application.objects.filter(user=self.eva).delete()

        response = self.create_exam(new_grade="7", attended_competition=self.day1.pk)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(self.application(self.eva).status, Status.PARTICIPATED)

    def test_notes_alone_need_attendance_too(self):
        response = self.create_exam(new_admin_note="Noted")

        self.assertEqual(response.data["code"], "attendance_required")

    def test_exam_without_grade_needs_no_attendance(self):
        response = self.create_exam()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_attendance_is_not_confirmed_by_those_who_may_not(self):
        self.examiner.groups.remove(self.national.admins)

        response = self.create_exam(new_grade="7")
        self.assertEqual(response.data["days"], [])

        response = self.create_exam(new_grade="7", attended_competition=self.day1.pk)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertNotEqual(self.application(self.eva).status, Status.PARTICIPATED)
        self.assertFalse(Grade.objects.exists())

    def test_the_day_must_be_a_started_one_of_the_event(self):
        other = make_competition(
            make_event("Other", start=self.day1.start),
            self.invitor.referee,
            start=self.day1.start,
        )
        for day in (other, self.later_day()):
            response = self.create_exam(new_grade="7", attended_competition=day.pk)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("attended_competition", response.data)
        self.assertFalse(Grade.objects.exists())

    def test_the_event_grade_there_is_changed_and_linked(self):
        self.attend((self.eva, "attended"))
        grade = Grade.objects.create(
            event=self.event, referee=self.eva, grade=6, admin_note="Kept"
        )

        response = self.create_exam(new_grade="8")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        grade.refresh_from_db()
        self.assertEqual((grade.grade, grade.admin_note), (Decimal(8), "Kept"))
        self.assertEqual(Examination.objects.get().grade, grade)

    def test_a_grade_entered_when_changing_the_exam_needs_attendance(self):
        self.create_exam()
        exam = Examination.objects.get()

        response = self.change_exam(exam, new_grade="7")
        self.assertEqual(response.data["code"], "attendance_required")

        response = self.change_exam(
            exam, new_grade="7", attended_competition=self.day1.pk
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        exam.refresh_from_db()
        self.assertEqual(exam.grade.event, self.event)

    def test_changing_the_value_of_an_event_grade_needs_attendance(self):
        grade = Grade.objects.create(event=self.event, referee=self.eva, grade=6)
        self.create_exam(grade=grade.pk)

        response = self.change_exam(Examination.objects.get(), new_grade="9")

        self.assertEqual(response.data["code"], "attendance_required")
        grade.refresh_from_db()
        self.assertEqual(grade.grade, Decimal(6))

    def test_queries_do_not_grow_with_the_days(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                response = self.create_exam(new_grade="7")
            self.assertEqual(response.data["code"], "attendance_required")
            return len(queries)

        self.examiner = User.objects.get(pk=self.examiner.pk)
        few = count()
        for _ in range(3):
            make_competition(self.event, self.invitor.referee, start=self.day1.start)
        self.examiner = User.objects.get(pk=self.examiner.pk)
        self.assertEqual(count(), few)


class TestGradeAdminForm(GradeTestCase):
    def form(self):
        from competition.admin import GradeAdminForm

        fields = {"event": self.event.pk, "referee": self.eva.pk, "grade": "7"}
        form_class = modelform_factory(Grade, form=GradeAdminForm, fields=list(fields))
        return form_class(data=fields)

    def test_grade_needs_attendance(self):
        self.assertFalse(self.form().is_valid())
        self.attend((self.eva, "attended"))
        self.assertTrue(self.form().is_valid())
