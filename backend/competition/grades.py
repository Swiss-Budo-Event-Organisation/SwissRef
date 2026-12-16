"""
Attendance and grades of the referees of an event.

Once a competition (tournament day) has started, the admins of the event's
categories, the head referees of the event and the commission confirm which
of the invited referees attended: their application becomes participated
or no show. A referee who attended any day of the
event may get one grade for the whole event, a decimal number from 1 to 10
with up to two decimal places. Not every referee gets one. An exam taken at
the event links to that grade instead of getting one of its own, so only
one grade is recorded; exams held outside an event link to a grade without
an event.

Who may do what with a grade:

- Every logged-in user may read the score of a grade, the graded referee
  and the event: the grades endpoint returns only these fields (minimal
  information, no notes) to them. Staff members and the admins and
  observers of a category (competition.permissions.can_list_grades), and
  those who may grade the event, get all details they may read. The
  graded referee reads their grades with all details, and changes their
  personal note, through their own endpoint.
- The observers of the event may enter and change them: those with the
  observer role in the invitation sent last for one of its days. The
  admins of the event's categories and its head referees may too if they
  are also observers of one of its categories: in the category's observer
  group, which grants the permission to change grades
  (competition.change_grade). Staff members may always. Nobody may grade
  themselves. Whoever may grade at an event may grade every referee who
  attended one of its days. Grades of exams held outside an event are for
  the commission and the examiners of the exam.
- The administrative note may be read and changed by the admins of the
  event's categories, its head referees and the commission.
- The note from the head referee (the public note) may be read by the
  graded referee, those who may grade, the head referees of the event,
  the admins of its categories and the commission; those who may grade may
  change it.
- The personal note is the graded referee's own: only they may read and
  change it.
- Grades and exams can be changed for EDIT_WINDOW after they were
  recorded. After that, only the commission may change them; the personal
  note can always be changed. The exception: those who record exams may
  change an exam and its grade through the exam's page at any time (see
  referee.permissions.can_edit_examination); the change log shows who did.
- Only users with Django's delete permission (competition.delete_grade)
  may delete a grade. Deleting only marks it deleted (see
  helper.models.SoftDeleteModel); superusers restore it in the Django
  admin.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db.models import Exists
from django.db.models import OuterRef
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from competition.backends import ALL_CATEGORIES
from competition.backends import has_event_perm
from competition.invitations import current_invited_as
from competition.invitations import head_referee_user_id
from competition.invitations import with_head_referee_user
from competition.models import Application
from competition.models import Competition
from competition.models import CompetitionCategory
from competition.models import Event
from competition.models import Grade
from competition.models import InvitedReferee
from referee.models import Referee
from referee.permissions import can_examine

if TYPE_CHECKING:
    from django.contrib.auth.models import User

    from referee.models import Examination

Status = Application.Status

MIN_GRADE = Decimal("1")
MAX_GRADE = Decimal("10")

# How long after they were recorded others than staff may change grades and
# exams.
EDIT_WINDOW = timedelta(weeks=4)

# The permission the observer groups grant: admins and head referees need it
# to grade (see may_grade_event).
GRADE_PERMISSION = "competition.change_grade"


def _active(user: User) -> bool:
    """Tell whether the user is a logged-in, active user."""
    return user is not None and user.is_authenticated and user.is_active


GRADE_ALL_EVENTS = "competition.grade_all_events"
EDIT_LOCKED = "competition.edit_locked_records"


def grades_everywhere(user: User) -> bool:
    """Tell whether the user may grade and confirm attendance at any event.

    That is the permission to grade at any event (the commission group grants
    it), which superusers have as well.
    """
    return _active(user) and user.has_perm(GRADE_ALL_EVENTS)


def is_locked(user: User, recorded: Grade | Examination | None) -> bool:
    """Tell whether a recorded grade or exam is read only for the user.

    It is once EDIT_WINDOW has passed since it was created, except for staff
    members.

    Args:
        user: The user.
        recorded: The grade or exam. None (nothing recorded yet) is never
            locked.

    Returns:
        True if the user may not change it any more.
    """
    if recorded is None or recorded.created is None:
        return False
    return recorded.created <= timezone.now() - EDIT_WINDOW and not (
        _active(user) and user.has_perm(EDIT_LOCKED)
    )


def head_referee_competitions(user: User, event: Event) -> list[Competition]:
    """The competitions of the event the user is the head referee of."""
    if not _active(user):
        return []
    return [
        competition
        for competition in event.competitions.all()
        if head_referee_user_id(competition) == user.pk
    ]


def is_head_referee_of_event(user: User, event: Event) -> bool:
    """Tell whether the user is a head referee at the event.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user is head referee of one of its competitions.
    """
    return bool(head_referee_competitions(user, event))


def is_invited_observer_of_event(user: User, event: Event) -> bool:
    """Tell whether the user is an observer in the last invitation of the event.

    Whether they are in an observer group is checked when they are invited
    (see InvitationFormSerializer), not afterwards.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user is an observer in the invitation sent last for one of
        the event's competitions.
    """
    if not _active(user):
        return False
    if hasattr(event, "user_invited_observer"):
        return event.user_invited_observer
    return (
        current_invited_as(user, InvitedReferee.Role.OBSERVER)
        .filter(invitation__competition__event=event)
        .exists()
    )


def observes_event_category(user: User, event: Event) -> bool:
    """Tell whether the user observes one of the event's categories.

    The observer group must grant the permission to change grades.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user is in such an observer group.
    """
    if not _active(user) or not user.has_perm(GRADE_PERMISSION):
        return False
    if hasattr(event, "user_observes_category"):
        return event.user_observes_category
    return CompetitionCategory.objects.filter(
        competition__event=event, observers__in=user.groups.all()
    ).exists()


def may_grade_event(user: User, event: Event) -> bool:
    """Tell whether the user may enter grades at the event.

    Staff members and its observers may; its admins and head referees if they
    also observe one of its categories. See the module docstring.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user may.
    """
    if not _active(user):
        return False
    if grades_everywhere(user) or is_invited_observer_of_event(user, event):
        return True
    return observes_event_category(user, event) and (
        is_event_admin(user, event) or is_head_referee_of_event(user, event)
    )


def _started(competition: Competition) -> bool:
    """Tell whether the competition has started."""
    return competition.start <= timezone.now()


def can_confirm_attendance(user: User, competition: Competition) -> bool:
    """Tell whether the user may confirm the attendance at the competition.

    The admins of the event's categories, its head referees and the commission
    may, once the competition has started.

    Args:
        user: The user.
        competition: The competition.

    Returns:
        True if the user may.
    """
    if not _active(user) or not _started(competition):
        return False
    event = competition.event
    return is_event_admin(user, event) or is_head_referee_of_event(user, event)


def can_open_attendance(user: User, competition: Competition) -> bool:
    """Tell whether the user may open the attendance of the competition.

    Those who may confirm it, and those who may grade at the event, once it
    has started.

    Args:
        user: The user.
        competition: The competition.

    Returns:
        True if the user may.
    """
    if can_confirm_attendance(user, competition):
        return True
    return _started(competition) and may_grade_event(user, competition.event)


def attended(referee: Referee, event: Event) -> bool:
    """Did the referee attend at least one day of the event?"""
    return Application.objects.filter(
        user=referee, competition__event=event, status=Status.PARTICIPATED
    ).exists()


def attended_ids(event: Event, referee_ids: Iterable[int]) -> set[int]:
    """The ids of the referees who attended at least one day of the event.

    Like `attended` for many referees with one query.

    Args:
        event: The event.
        referee_ids: The ids of the referees to check.

    Returns:
        The ids of those who attended.
    """
    return set(
        Application.objects.filter(
            user__in=list(referee_ids),
            competition__event=event,
            status=Status.PARTICIPATED,
        ).values_list("user_id", flat=True)
    )


def can_grade(user: User, event: Event, referee: Referee) -> bool:
    """Tell whether the user may enter or change the grade of the referee.

    See may_grade_event; nobody grades themselves.

    Args:
        user: The user.
        event: The event.
        referee: The referee to grade.

    Returns:
        True if the user may.
    """
    if not _active(user) or referee.user_id == user.pk:
        return False
    return may_grade_event(user, event)


def can_change_grade(user: User, grade: Grade) -> bool:
    """Tell whether the user may change the grade.

    See can_grade for grades of an event; grades of exams outside an event
    are for the commission and the examiners of the exam's license. See
    is_locked for older grades.

    Args:
        user: The user.
        grade: The grade.

    Returns:
        True if the user may.
    """
    if is_locked(user, grade):
        return False
    if grade.event is not None:
        if not _active(user) or grade.referee.user_id == user.pk:
            return False
        return _grades_event_of(user, grade)
    if not _active(user) or grade.referee.user_id == user.pk:
        return False
    return grades_everywhere(user) or any(
        can_examine(user, exam.license) for exam in grade.examinations.all()
    )


def can_delete_grade(user: User, grade: Grade) -> bool:
    """See the module docstring: Django's delete permission."""
    return _active(user) and user.has_perm("competition.delete_grade")


def grade_problem(
    event: Event, referee: Referee, attended_ids: set[int] | None = None
) -> str | None:
    """Why the referee can't get a grade for the event, or None if they can.

    Args:
        event: The event.
        referee: The referee.
        attended_ids: The ids of the referees who attended, if the caller
            has them already (saves a query).
    """
    if attended_ids is not None:
        present = referee.pk in attended_ids
    else:
        present = attended(referee, event)
    if not present:
        return _("Only referees who attended the event can get a grade.")
    return None


def is_event_admin(user: User, event: Event | None) -> bool:
    """Those who may change the event: admins of one of its categories, and
    those who act in all categories."""
    if not _active(user):
        return False
    if event is None:
        return grades_everywhere(user)
    return has_event_perm(user, "competition.change_event", event)


def can_edit_admin_note(user: User, event: Event | None) -> bool:
    """The admins of the event, its head referees and the commission."""
    if is_event_admin(user, event):
        return True
    return event is not None and is_head_referee_of_event(user, event)


def _heads_event_of(user: User, grade: Grade) -> bool:
    """Is the user a head referee of the grade's event? See with_user_roles."""
    if hasattr(grade, "user_heads_event"):
        return grade.user_heads_event
    return grade.event is not None and is_head_referee_of_event(user, grade.event)


def _admins_event_of(user: User, grade: Grade) -> bool:
    """is_event_admin for the grade's event. See with_user_roles."""
    if not hasattr(grade, "user_admins_event"):
        return is_event_admin(user, grade.event)
    if not _active(user):
        return False
    if not user.has_perm("competition.change_event"):
        return False
    return grade.user_admins_event or user.has_perm(ALL_CATEGORIES)


def _grades_event_of(user: User, grade: Grade) -> bool:
    """may_grade_event for the grade's event. See with_user_roles."""
    if grade.event is None or not _active(user):
        return False
    if not hasattr(grade, "user_invited_observer"):
        return may_grade_event(user, grade.event)
    if grades_everywhere(user) or grade.user_invited_observer:
        return True
    observes = user.has_perm(GRADE_PERMISSION) and grade.user_observes_category
    return observes and (_admins_event_of(user, grade) or _heads_event_of(user, grade))


def can_see_admin_note(user: User, grade: Grade) -> bool:
    """See can_edit_admin_note."""
    if _admins_event_of(user, grade):
        return True
    return grade.event is not None and _active(user) and _heads_event_of(user, grade)


def can_change_admin_note(user: User, grade: Grade) -> bool:
    """See can_edit_admin_note and is_locked."""
    return can_see_admin_note(user, grade) and not is_locked(user, grade)


def can_see_feedback_note(user: User, grade: Grade) -> bool:
    """Tell whether the user may read the grade's feedback note.

    Args:
        user: The user.
        grade: The grade.

    Returns:
        True for the graded referee, whoever entered the grade, and those who
        may read the admin note or grade at the event.
    """
    if not _active(user):
        return False
    return (
        grade.referee.user_id == user.pk
        or grade.entered_by_id == user.pk
        or can_see_admin_note(user, grade)
        or _grades_event_of(user, grade)
    )


def can_manage_grade(user: User, grade: Grade) -> bool:
    """Tell whether the user may open the grade through the admin endpoint.

    Staff members, the admins and observers of a category, those who may
    grade it or read its administrative note may. The graded referee uses
    their own endpoint.

    Args:
        user: The user.
        grade: The grade.

    Returns:
        True if the user may.
    """
    from competition.permissions import can_list_grades

    if not _active(user):
        return False
    return (
        can_list_grades(user)
        or can_see_admin_note(user, grade)
        or _grades_event_of(user, grade)
        or can_change_grade(user, grade)
    )


def can_edit_personal_note(user: User, grade: Grade) -> bool:
    """Tell whether the user may edit the grade's personal note.

    Args:
        user: The user.
        grade: The grade.

    Returns:
        True for the graded referee only.
    """
    return _active(user) and grade.referee.user_id == user.pk


def with_user_roles(grades: QuerySet[Grade], user: User) -> QuerySet[Grade]:
    """Annotate the user's roles at the grades' events.

    It marks whether the user is a head referee of the grade's event
    (`user_heads_event`), an observer in its invitations
    (`user_invited_observer`) and in the admin group (`user_admins_event`) or
    the observer group (`user_observes_category`) of one of its categories, in
    the same query, so the checks above need no query per grade. They are only
    true for this user.

    Args:
        grades: The grades.
        user: The user.

    Returns:
        The annotated grades.
    """
    if not _active(user):
        return grades
    heads = with_head_referee_user(
        Competition.objects.filter(event=OuterRef("event"))
    ).filter(head_referee_user=user.pk)
    groups = user.groups.all()
    categories = CompetitionCategory.objects.filter(
        competition__event=OuterRef("event")
    )
    invited = current_invited_as(user, InvitedReferee.Role.OBSERVER).filter(
        invitation__competition__event=OuterRef("event")
    )
    return grades.annotate(
        user_heads_event=Exists(heads),
        user_admins_event=Exists(categories.filter(admins__in=groups)),
        user_observes_category=Exists(categories.filter(observers__in=groups)),
        user_invited_observer=Exists(invited),
    )


def visible_grades(user: User) -> QuerySet[Grade]:
    """The grades the user may read: every grade for a logged-in user."""
    if not _active(user):
        return Grade.objects.none()
    grades = (
        Grade.objects.select_related("event", "referee__user", "entered_by")
        .prefetch_related("examinations__license")
        .order_by("-event__start", "referee__user__last_name", "pk")
    )
    return with_user_roles(grades, user)
