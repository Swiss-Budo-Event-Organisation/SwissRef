from datetime import date
from decimal import Decimal

from django.test import TestCase

import audit
from accounts import deletion
from audit.models import LogEntry
from competition.models import Grade
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense


def entries(**filters):
    return LogEntry.objects.filter(**filters).order_by("id")


class GradeLogTests(TestCase):
    def setUp(self):
        self.head = make_user("head", is_staff=True)
        self.user = make_user("anna", first_name="Anna")
        self.referee = self.user.referee
        self.event = make_event("Open")

    def grade(self, **kwargs):
        with audit.scope(actor=self.head.__class__.objects.get(pk=self.head.pk)):
            return Grade.objects.create(
                event=self.event, referee=self.referee, grade=8, **kwargs
            )

    def test_create_change_delete_restore(self):
        grade = self.grade(feedback_note="Good")
        with audit.scope(actor=self.head):
            grade.grade = Decimal("9")
            grade.save()
            grade.soft_delete()
            grade.restore()
        actions = [e.action for e in entries(target_type__model="grade")]
        self.assertEqual(actions, ["created", "updated", "deleted", "restored"])
        updated = entries(target_type__model="grade", action="updated").get()
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in updated.changes],
            [("grade", "8.00", "9.00")],
        )

    def test_grade_shows_on_the_referee(self):
        grade = self.grade()
        entry = entries(target_type__model="grade", target_id=str(grade.pk)).get()
        self.assertEqual(
            (entry.related_type.model, entry.related_id),
            ("referee", str(self.referee.pk)),
        )

    def test_the_personal_note_is_not_logged(self):
        grade = self.grade(personal_note="Only for me", admin_note="Admin")
        grade.personal_note = "Changed secret"
        grade.save()
        dump = " ".join(str(e.changes) for e in entries(target_type__model="grade"))
        self.assertIn("Admin", dump)
        self.assertNotIn("Only for me", dump)
        self.assertNotIn("secret", dump)
        # A change of the personal note alone leaves no entry.
        self.assertEqual(entries(target_type__model="grade").count(), 1)


class ExaminationLogTests(TestCase):
    def setUp(self):
        self.referee = make_user("anna").referee

    def exam(self):
        return Examination.objects.create(
            candidate=self.referee,
            license=RefereeLicense.objects.get(name="Regional"),
            date=date(2026, 5, 1),
        )

    def test_exam_is_logged_on_the_candidate(self):
        exam = self.exam()
        exam.passed = False
        exam.save()
        exam.soft_delete()
        exam.restore()
        rows = entries(target_type__model="examination")
        self.assertEqual(
            [e.action for e in rows], ["created", "updated", "deleted", "restored"]
        )
        self.assertEqual(rows[0].related_id, str(self.referee.pk))
        self.assertEqual(rows[0].related_type.model, "referee")

    def test_anonymising_removes_grades_and_exams_from_the_log(self):
        staff = make_user("staff", is_staff=True)
        user = make_user("bea", first_name="Bea")
        referee = user.referee
        event = make_event("Open")
        with audit.scope(actor=staff):
            Grade.objects.create(
                event=event, referee=referee, grade=7, feedback_note="Needs work"
            )
            Examination.objects.create(
                candidate=referee,
                license=RefereeLicense.objects.get(name="Regional"),
                date=date(2026, 5, 1),
            )
        deletion.delete_account(user, by=staff, notify=False)
        deletion.anonymise(user)
        self.assertFalse(
            entries(target_type__model__in=["grade", "examination"]).exists()
        )
        dump = " ".join(str(e.changes) for e in LogEntry.objects.all())
        self.assertNotIn("Needs work", dump)
