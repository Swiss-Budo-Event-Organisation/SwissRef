"""
Confirming the attendance at a competition and grading those who attended,
in two steps.

1. Attendance: every referee invited in the invitation sent last is listed.
   The head referee or a staff member marks each as attended, no show or
   cancelled (their invitation is cancelled); there is no other choice.
   Referees who were not invited but came anyway are added as attended;
   they count as referees. Referees who no longer attended any day of the
   event lose their grade, and those who didn't attend this competition
   the exam recorded for it.
2. Grades: everyone who attended may get a grade for the event and, from
   the head referee, a note; exam candidates also get an exam result,
   which links to their grade (see referee.models.Examination). Only
   examiners of the license may record exams (see _save_exam); the
   license is the next higher one by default (see next_licenses).

Both steps list the referees in alphabetical order by surname. Who may do
what with grades and notes is in competition.grades.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING
from typing import Any

from django.db import transaction
from django.db.models import Prefetch
from django.db.models import prefetch_related_objects
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError

import audit
from competition.grades import attended
from competition.grades import attended_ids
from competition.grades import can_confirm_attendance
from competition.grades import can_edit_admin_note
from competition.grades import can_grade
from competition.grades import grade_problem
from competition.grades import is_locked
from competition.grades import may_grade_event
from competition.grades import with_user_roles
from competition.invitations import head_referee
from competition.invitations import latest_sent
from competition.invitations import with_head_referee_user
from competition.models import Application
from competition.models import Competition
from competition.models import Grade
from competition.models import InvitedReferee
from referee.models import Examination
from referee.models import Referee
from referee.models import RefereeLicense
from referee.models import highest_license
from referee.permissions import can_examine
from referee.permissions import examinable_licenses

if TYPE_CHECKING:
    from django.contrib.auth.models import User

    from competition.models import Event

Status = Application.Status
Role = InvitedReferee.Role

ATTENDED = "attended"
NO_SHOW = "no_show"
CANCELLED = "cancelled"
CHOICES = [
    (ATTENDED, gettext_lazy("Attended")),
    (NO_SHOW, gettext_lazy("No show")),
    (CANCELLED, gettext_lazy("Cancelled")),
]
STATUS_OF = {
    ATTENDED: Status.PARTICIPATED,
    NO_SHOW: Status.NOSHOW,
    CANCELLED: Status.CANCELLED,
}
ATTENDANCE_OF = {status: choice for choice, status in STATUS_OF.items()}

# Referees added to the attendance without an invitation stay listed with
# these statuses; once cancelled they are gone.
ADDED_STATUSES = (Status.PARTICIPATED, Status.NOSHOW)


LOCKED_GRADE = gettext_lazy(
    "The grade was recorded more than four weeks ago; only System "
    "Administrators may change it now."
)
LOCKED_EXAM = gettext_lazy(
    "The exam was recorded more than four weeks ago; only System "
    "Administrators may change it now."
)


class AttendanceError(Exception):
    """The attendance or grades can't be saved; `errors` says why."""

    def __init__(self, errors: list[str]) -> None:
        """Collect the problems of saving the attendance or the grades.

        Args:
            errors: The messages, one for each problem.
        """
        super().__init__("; ".join(errors))
        self.errors = errors


class AttendanceRequired(APIException):
    """
    Refuses a grade for an event the referee has no confirmed attendance at.
    `days` lists the competitions the user may confirm it for, so the
    frontend can ask which one they attended.
    """

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "attendance_required"

    def __init__(self, referee: Referee, days: list[Competition]) -> None:
        """Say who is missing and which days the user may confirm.

        Args:
            referee: The referee without attendance.
            days: The competitions the user may confirm, maybe none.
        """
        super().__init__()
        if days:
            message = _(
                "%(name)s has no confirmed attendance at this event. "
                "Say which day they attended."
            )
        else:
            message = _(
                "%(name)s has no confirmed attendance at this event, so no grade "
                "can be saved. An admin of the event or its head referee can "
                "confirm it."
            )
        # Kept as they are, so the frontend gets numbers and dates.
        self.detail = {
            "detail": message % {"name": referee.name},
            "code": self.default_code,
            "days": [{"id": day.pk, "start": day.start} for day in days],
        }


def confirmable_days(event: Event, user: User) -> list[Competition]:
    """The competitions of the event the user may confirm attendance at.

    Args:
        event: The event.
        user: The user.

    Returns:
        The started competitions, earliest first, none if the user may not
        confirm attendance at the event. It takes the same queries for any
        number of days.
    """
    prefetch_related_objects(
        [event],
        Prefetch(
            "competitions",
            queryset=with_head_referee_user(Competition.objects.order_by("start")),
        ),
    )
    now = timezone.now()
    started = [day for day in event.competitions.all() if day.start <= now]
    # Who may confirm is the same for every day of the event.
    if started and can_confirm_attendance(user, started[0]):
        return started
    return []


def mark_attended(competition: Competition, referee: Referee) -> None:
    """Record that the referee attended the competition, invited or not."""
    application, created = Application.objects.get_or_create(
        user=referee,
        competition=competition,
        defaults={"status": Status.PARTICIPATED},
    )
    if not created:
        application.status = Status.PARTICIPATED
        application.save(update_fields=["status", "modified"])


def ensure_attendance(
    event: Event, referee: Referee, user: User, day: Competition | None
) -> None:
    """Check that the referee attended the event, before a grade is saved.

    Without attendance, `day` is recorded as attended if the user may confirm
    it. Call it in the transaction that saves the grade.

    Args:
        event: The event of the grade.
        referee: The graded referee.
        user: The user who saves the grade.
        day: The competition the user says the referee attended, if any.

    Raises:
        AttendanceRequired: If there is no attendance and no day was sent.
        PermissionDenied: If the user may not confirm attendance.
        ValidationError: If the day is no started day of the event.
    """
    # Imported here: api.views imports this module.
    from api.views import ensure_not_archived

    if attended(referee, event):
        return
    days = confirmable_days(event, user)
    if day is None:
        raise AttendanceRequired(referee, days)
    if not days:
        raise PermissionDenied(
            detail=_("You may not confirm the attendance at this event.")
        )
    if day not in days:
        raise ValidationError(
            {"attended_competition": [_("Choose a day of the event that has started.")]}
        )
    ensure_not_archived(event)
    mark_attended(day, referee)


@dataclass
class Row:
    """A referee on the attendance list."""

    application: Application
    role: str
    invited: bool

    @property
    def referee(self) -> Referee:
        """Give the referee of the row."""
        return self.application.user

    @property
    def attendance(self) -> str | None:
        """Give the attendance of the row, derived from the application's status."""
        return ATTENDANCE_OF.get(self.application.status)

    @property
    def role_display(self) -> str:
        """Give the role of the row as the text to show."""
        return str(Role(self.role).label)


def name_key(referee: Referee) -> tuple[str, str, str]:
    """Alphabetical order by surname, then first name."""
    user = referee.user
    return (
        user.last_name.lower(),
        user.first_name.lower(),
        user.username.lower(),
    )


def attendance_rows(competition: Competition) -> list[Row]:
    """List the referees on the attendance list.

    These are the referees invited in the invitation sent last and those
    added to the attendance.

    Args:
        competition: The competition.

    Returns:
        The rows, by surname.
    """
    rows = []
    invitation = latest_sent(competition)
    invited_ids = set()
    if invitation is not None:
        for invited in invitation.invited_referees.select_related(
            "application__user__user__account", "application__competition__event"
        ):
            rows.append(Row(invited.application, invited.role, invited=True))
            invited_ids.add(invited.application_id)
    added = (
        competition.applications.filter(status__in=ADDED_STATUSES)
        .exclude(pk__in=invited_ids)
        .select_related("user__user__account", "competition__event")
    )
    rows += [Row(application, Role.REFEREE, invited=False) for application in added]
    return sorted(rows, key=lambda row: name_key(row.referee))


def competition_exam(competition: Competition, referee: Referee) -> Examination | None:
    """Find the exam the referee took at the competition.

    Args:
        competition: The competition.
        referee: The candidate.

    Returns:
        The examination, None if there is none.
    """
    return Examination.objects.filter(
        competition=competition, candidate=referee
    ).first()


@transaction.atomic
def save_attendance(
    competition: Competition,
    entries: list[dict],
    added: list[Referee],
    user: User | None = None,
) -> list[str]:
    """Save step 1 of the attendance: who attended.

    The attendance of the listed referees is saved (`application` and
    `attendance`, one of CHOICES; those left out stay as they are) and the
    referees in `added` are added as attended. A grade or exam the user may
    no longer change (see is_locked) is not removed: the attendance is not
    saved then.

    Args:
        competition: The competition.
        entries: The attendance of the referees on the list.
        added: The referees to add as attended.
        user: The user who saves it.

    Returns:
        The names of the referees whose grade or exam was removed because
        they no longer attended.

    Raises:
        AttendanceError: If the attendance cannot be saved.
    """
    rows = {row.application.pk: row for row in attendance_rows(competition)}
    errors = []
    now = timezone.now()
    changed = []
    for entry in entries:
        row = rows.get(entry["application"])
        if row is None:
            raise AttendanceError([_("A referee is not on the attendance list.")])
        status = STATUS_OF[entry["attendance"]]
        if row.application.status != status:
            row.application.status = status
            row.application.modified = now
            changed.append(row.application)
    audit.bulk_save(changed, ["status", "modified"])

    listed = {row.referee.pk for row in rows.values()}
    for referee in added:
        if referee.pk in listed:
            errors.append(f"{referee.name} is already on the list.")
            continue
        mark_attended(competition, referee)
    if errors:
        transaction.set_rollback(True)
        raise AttendanceError(errors)
    return _remove_grades_of_absent(competition, rows.values(), user)


def _remove_grades_of_absent(
    competition: Competition, rows: Iterable[Row], user: User | None = None
) -> list[str]:
    """Delete the grades and exams of referees who did not attend.

    Nothing is deleted if one of the entries is locked for the user.

    Args:
        competition: The competition.
        rows: The rows of the attendance list.
        user: The user who saves the attendance. Locks are not checked
            without one.

    Returns:
        The names of the referees whose grade or exam was removed.

    Raises:
        AttendanceError: If an entry is locked, after rolling back.
    """
    event = competition.event
    rows = list(rows)
    ids = [row.referee.pk for row in rows]
    exams: dict[int, list[Examination]] = {}
    for exam in Examination.objects.filter(
        competition=competition, candidate__in=ids
    ).select_related("license", "candidate__user"):
        exams.setdefault(exam.candidate_id, []).append(exam)
    event_grades: dict[int, list[Grade]] = {}
    for grade in Grade.objects.filter(event=event, referee__in=ids).select_related(
        "event", "referee__user"
    ):
        event_grades.setdefault(grade.referee_id, []).append(grade)
    present = attended_ids(event, ids)
    removed = []
    errors = []
    for row in rows:
        referee = row.referee
        doomed = []
        if row.application.status != Status.PARTICIPATED:
            doomed += exams.get(referee.pk, [])
        if referee.pk not in present:
            doomed += event_grades.get(referee.pk, [])
        if user is not None and any(is_locked(user, entry) for entry in doomed):
            errors.append(
                f"{referee.name}: "
                + _(
                    "The grade or exam was recorded more than four weeks ago; "
                    "only System Administrators may remove it now."
                )
            )
            continue
        for entry in doomed:
            entry.delete()
        if doomed:
            removed.append(referee.name)
    if errors:
        transaction.set_rollback(True)
        raise AttendanceError(errors)
    return sorted(removed)


@transaction.atomic
def save_grades(competition: Competition, entries: list[dict], user: User) -> None:
    """Save step 2 of the attendance: grades and exams.

    The grades of the referees who attended and the exam results of the exam
    candidates are saved, all or nothing. Each entry has the `application`
    and may have the `grade` (None removes it), the notes and the `exam`
    (None removes it). Keys left out stay as they are.

    Args:
        competition: The competition.
        entries: The grades and exams of the referees.
        user: The user who saves them.

    Raises:
        AttendanceError: If one of them cannot be saved.
    """
    event = competition.event
    rows = {row.application.pk: row for row in attendance_rows(competition)}
    may_admin = can_edit_admin_note(user, event)
    # What is saved already, looked up once for all of them.
    ids = [row.referee.pk for row in rows.values()]
    known = Known(
        grades={
            grade.referee_id: grade
            for grade in Grade.objects.filter(event=event, referee__in=ids)
            .select_related("event", "referee__user")
            .order_by("-pk")
        },
        exams={},
        attended=attended_ids(event, ids),
    )
    for exam in (
        Examination.objects.filter(competition=competition, candidate__in=ids)
        .select_related("license", "candidate__user")
        .order_by("-pk")
    ):
        known.exams[exam.candidate_id] = exam
    errors = []
    for entry in entries:
        row = rows.get(entry["application"])
        if row is None:
            raise AttendanceError([_("A referee is not on the attendance list.")])
        referee = row.referee
        if row.application.status != Status.PARTICIPATED:
            errors.append(f"{referee.name}: Only referees who attended get a grade.")
            continue
        error = save_grade(event, referee, entry, user, may_admin, known)
        if error is None and "exam" in entry:
            error = _save_exam(competition, row, entry["exam"], user, known)
        if error is None:
            # A new or removed grade changes the grade the exam links to.
            _link_exam_grade(competition, referee, known)
        if error is not None:
            errors.append(f"{referee.name}: {error}")
    if errors:
        transaction.set_rollback(True)
        raise AttendanceError(errors)


def next_licenses(referees: Iterable[Referee]) -> dict[int, RefereeLicense | None]:
    """Pick the license each exam candidate takes by default.

    Args:
        referees: The candidates.

    Returns:
        By the candidates' ids the next higher license than the highest they
        passed, the lowest if they have none, and their own if there is none
        higher. It takes the same queries for any number of candidates.
    """
    referees = list(referees)
    passed: dict[int, list[RefereeLicense]] = {}
    for exam in Examination.objects.filter(
        candidate__in=referees, passed=True
    ).select_related("license__parent"):
        passed.setdefault(exam.candidate_id, []).append(exam.license)
    # The lowest license is no other license's next higher one.
    lowest = None
    if len(passed) < len({referee.pk for referee in referees}):
        lowest = (
            RefereeLicense.objects.filter(child__isnull=True).order_by("pk").first()
        )
    result: dict[int, RefereeLicense | None] = {}
    for referee in referees:
        highest = highest_license(passed.get(referee.pk, []))
        result[referee.pk] = lowest if highest is None else highest.parent or highest
    return result


@dataclass
class Known:
    """
    The grades and exams saved before the grades are saved, by referee id,
    which the saving keeps up to date, so that it takes the same queries for
    any number of referees.
    """

    grades: dict[int, Grade]
    exams: dict[int, Examination]
    attended: set[int]


def _link_exam_grade(
    competition: Competition, referee: Referee, known: Known | None = None
) -> None:
    """Link the exam recorded for the competition to the current grade."""
    if known is None:
        exam = competition_exam(competition, referee)
    else:
        exam = known.exams.get(referee.pk)
    if exam is None:
        return
    if known is None:
        grade = Grade.objects.filter(event=competition.event, referee=referee).first()
    else:
        grade = known.grades.get(referee.pk)
    if exam.grade_id != (grade.pk if grade is not None else None):
        exam.grade = grade
        exam.save(update_fields=["grade"])


def _unchanged(exam: Examination, data: dict[str, Any]) -> bool:
    """Tell whether the exam data repeats the saved exam.

    Args:
        exam: The saved exam, if any.
        data: The sent exam.

    Returns:
        True if license and result are the same.
    """
    if exam is None or exam.license_id != data["license"].pk:
        return False
    return exam.passed == data["passed"]


def _save_exam(
    competition: Competition,
    row: Row,
    data: dict[str, Any] | None,
    user: User,
    known: Known | None = None,
) -> str | None:
    """Save the exam result of an exam candidate.

    Only examiners of the license may record, change or remove it, and
    nobody their own exam. Sending the exam unchanged is always fine.

    Args:
        competition: The competition.
        row: The row of the candidate.
        data: The exam, None to remove it.
        user: The user who saves it.
        known: What is saved already, if the caller looked it up.

    Returns:
        What is wrong, None if the exam was saved.
    """
    referee = row.referee
    if known is None:
        exam = competition_exam(competition, referee)
    else:
        exam = known.exams.get(referee.pk)
    if row.role != Role.EXAM_CANDIDATE:
        return _("Only exam candidates get an exam result.") if data else None
    if (data is None and exam is None) or (data is not None and _unchanged(exam, data)):
        return None
    if referee.user_id == user.pk:
        return _("You can't record your own exam.")
    if is_locked(user, exam):
        return LOCKED_EXAM
    for license in {exam.license if exam else None, data["license"] if data else None}:
        if license is not None and not can_examine(user, license):
            return _(
                "Only examiners of the %(license)s license may record this exam."
            ) % {"license": license}
    if data is None:
        exam.delete()
        if known is not None:
            known.exams.pop(referee.pk, None)
        return None
    if exam is None:
        head = head_referee(competition)
        exam = Examination(
            competition=competition,
            candidate=referee,
            chief_examiner=head if head != referee else None,
        )
    exam.license = data["license"]
    exam.passed = data["passed"]
    exam.date = timezone.localdate(competition.start)
    if known is None:
        exam.grade = Grade.objects.filter(
            event=competition.event, referee=referee
        ).first()
    else:
        exam.grade = known.grades.get(referee.pk)
    exam.save()
    if known is not None:
        known.exams[referee.pk] = exam
    return None


def save_grade(
    event: Event,
    referee: Referee,
    entry: dict[str, Any],
    user: User,
    may_admin: bool,
    known: Known | None = None,
) -> str | None:
    """Save the grade of one entry.

    A grade without a value holds only notes; one without notes either is
    removed, unless the referee wrote a personal note on it.

    Args:
        event: The event.
        referee: The graded referee.
        entry: The sent grade and notes.
        user: The user who saves it.
        may_admin: Whether the user may write the admin note.
        known: What is saved already, if the caller looked it up.

    Returns:
        What is wrong, None if the grade was saved.
    """
    if not {"grade", "feedback_note", "admin_note"} & entry.keys():
        return None
    if known is None:
        grade = Grade.objects.filter(event=event, referee=referee).first()
    else:
        grade = known.grades.get(referee.pk)
    old_value = grade.grade if grade is not None else None
    old_feedback = grade.feedback_note if grade is not None else ""
    old_admin_note = grade.admin_note if grade is not None else ""
    value = entry.get("grade", old_value)
    feedback = entry.get("feedback_note", old_feedback)
    admin_note = entry.get("admin_note", old_admin_note)

    new_value = value != old_value
    new_feedback = feedback != old_feedback
    new_admin_note = admin_note != old_admin_note
    if not (new_value or new_feedback or new_admin_note):
        return None
    if is_locked(user, grade):
        return LOCKED_GRADE
    if (new_value or new_feedback) and not can_grade(user, event, referee):
        return _("You may not grade this referee.")
    if new_admin_note and not may_admin:
        return _("You may not write the administrative note.")

    if value is None and not feedback.strip() and not admin_note.strip():
        if grade is not None:
            if grade.personal_note:
                grade.grade, grade.feedback_note, grade.admin_note = None, "", ""
                grade.save()
            else:
                grade.delete()
                if known is not None:
                    known.grades.pop(referee.pk, None)
        return None

    if grade is None or (new_value and value is not None):
        problem = grade_problem(
            event, referee, known.attended if known is not None else None
        )
        if problem is not None:
            return problem
    if grade is None:
        grade = Grade(event=event, referee=referee)
    if new_value:
        grade.grade = value
        grade.entered_by = user
    elif grade.pk is None:
        grade.entered_by = user
    grade.feedback_note = feedback
    grade.admin_note = admin_note
    grade.save()
    if known is not None:
        known.grades[referee.pk] = grade
    return None


def _exam_data(exam: Examination | None) -> dict | None:
    """Describe an exam for the attendance page.

    Args:
        exam: The exam, if any.

    Returns:
        Its id, license, license name and result, None without an exam.
    """
    if exam is None:
        return None
    return {
        "id": exam.pk,
        "license": exam.license_id,
        "license_name": exam.license.name,
        "passed": exam.passed,
    }


def attendance_read_only(competition: Competition) -> dict:
    """Describe the attendance for a viewer of the category.

    That is who is on the attendance list, their role and whether they
    attended, without grades, exams and notes.

    Args:
        competition: The competition.

    Returns:
        The page's data.
    """
    return {
        "read_only": True,
        "competition": {
            "id": competition.pk,
            "event": competition.event_id,
            "event_name": competition.event.name,
            "start": competition.start,
        },
        "referees": [
            {
                "application": row.application.pk,
                "name": row.referee.name,
                "role_display": str(row.role_display),
                "attendance": row.attendance,
            }
            for row in attendance_rows(competition)
        ],
    }


def attendance_overview(competition: Competition, user: User) -> dict:
    """Describe what both steps of the attendance show.

    That is the competition and the referees on the attendance list by
    surname (see attendance_rows), with their attendance, their grade for the
    event, the exam recorded for the competition and what the user may do.

    Args:
        competition: The competition.
        user: The user who looks at it.

    Returns:
        The competition and the referees.
    """
    # Imported here: competition.serializers imports this module.
    from competition.serializers import GradeSerializer

    event = competition.event
    rows = attendance_rows(competition)
    referee_ids = [row.referee.pk for row in rows]
    licenses = next_licenses(
        row.referee for row in rows if row.role == InvitedReferee.Role.EXAM_CANDIDATE
    )
    # The user's roles at the event are the same for every referee: they are
    # looked up once here and on the grades (see with_user_roles).
    may_grade = may_grade_event(user, event)
    event_grades = {
        g.referee_id: g
        for g in with_user_roles(
            Grade.objects.filter(event=event, referee__in=referee_ids)
            .select_related("event", "referee__user", "entered_by")
            .prefetch_related("examinations__license"),
            user,
        )
    }
    exams = {
        exam.candidate_id: exam
        for exam in competition.examinations.select_related("license")
    }
    other_days = set(
        Application.objects.filter(
            competition__event=event,
            user__in=referee_ids,
            status=Application.Status.PARTICIPATED,
        )
        .exclude(competition=competition)
        .values_list("user_id", flat=True)
    )
    context = {"user": user}
    referees = []
    for row in rows:
        application = row.application
        referee = row.referee
        grade = event_grades.get(referee.pk)
        exam = exams.get(referee.pk)
        locked = is_locked(user, grade) or is_locked(user, exam)
        referees.append(
            {
                "application": application.pk,
                "referee": referee.pk,
                "name": referee.name,
                "role": row.role,
                "role_display": row.role_display,
                "invited": row.invited,
                "status": application.status,
                "status_display": str(application.get_status_display()),
                "attendance": row.attendance,
                "attended_other_day": referee.pk in other_days,
                # Nobody grades themselves (see can_grade).
                "can_grade": may_grade and referee.user_id != user.pk and not locked,
                # Recorded more than four weeks ago: read-only for the user.
                "locked": locked,
                "grade": (
                    GradeSerializer(grade, context=context).data
                    if grade is not None
                    else None
                ),
                "exam": _exam_data(exam),
                "next_license": (
                    license.pk
                    if (license := licenses.get(referee.pk)) is not None
                    else None
                ),
            }
        )
    return {
        "competition": {
            "id": competition.pk,
            "event": event.pk,
            "event_name": event.name,
            "start": competition.start,
            "end": competition.start + competition.duration,
            "days": event.competitions.count(),
            "desired_level": competition.desired_level_id,
        },
        # Observers enter grades but don't confirm the attendance.
        "can_confirm_attendance": can_confirm_attendance(user, competition),
        "can_edit_admin_note": can_edit_admin_note(user, event),
        # Head referees without the observer role only confirm the attendance.
        "can_enter_grades": may_grade,
        # The licenses whose exams the user may record.
        "examinable_licenses": list(
            examinable_licenses(user).values_list("pk", flat=True)
        ),
        "referees": referees,
    }
