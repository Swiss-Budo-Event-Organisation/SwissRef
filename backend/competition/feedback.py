"""
Who may give, read and change contest feedback.

The head referees and observers in the invitation sent last for one of its
days, the admins of any of an event's categories and the system
administrators give feedback on the referees invited to a day of the event,
from that day on. Nobody rates themselves.

Feedback is read by its author, by the event's head referees and invited
observers, by the admins of its categories and by the system
administrators. The assessed referee reads it once the event has ended,
whatever other role they have.

Authors change their entries for as long as grades can be changed (see
competition.grades.is_locked); system administrators at any time. Deleting
takes Django's delete permission and only marks the entry deleted.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db.models import DateTimeField
from django.db.models import Exists
from django.db.models import ExpressionWrapper
from django.db.models import F
from django.db.models import OuterRef
from django.db.models import Q
from django.db.models import QuerySet
from django.db.models import Subquery
from django.utils import timezone

from competition import grades
from competition.backends import ALL_CATEGORIES
from competition.invitations import current_invited_as
from competition.invitations import with_head_referee_user
from competition.models import Application
from competition.models import Competition
from competition.models import CompetitionCategory
from competition.models import ContestFeedback
from competition.models import Event
from competition.models import Invitation
from competition.models import InvitedReferee
from referee.models import Referee

if TYPE_CHECKING:
    from django.contrib.auth.models import User

# Invited in these roles, a person does not referee and gets no feedback.
NOT_REFEREEING = (
    InvitedReferee.Role.OBSERVER,
    InvitedReferee.Role.SPORT_COMMISSIONER,
)


def _active(user: User) -> bool:
    """Tell whether the user is a logged-in, active user."""
    return user is not None and user.is_authenticated and user.is_active


def _headed(user: User) -> QuerySet[Competition]:
    """The competitions the user is the head referee of."""
    return with_head_referee_user(Competition.objects.all()).filter(
        head_referee_user=user.pk
    )


def _administered(user: User) -> QuerySet[Competition]:
    """The competitions in a category the user administers."""
    categories = CompetitionCategory.objects.filter(admins__in=user.groups.all())
    return Competition.objects.filter(category__in=categories)


def may_give_feedback(user: User, event: Event) -> bool:
    """Tell whether the user may give feedback at the event.

    Args:
        user: The user.
        event: The event.

    Returns:
        True for its head referees and invited observers, for the admins of one
        of its categories and for the system administrators.
    """
    if not _active(user):
        return False
    return (
        grades.is_event_admin(user, event)
        or grades.is_invited_observer_of_event(user, event)
        or _headed(user).filter(event=event).exists()
    )


def feedback_events(user: User) -> set[int] | None:
    """The events the user may give feedback at, None for every event.

    Like may_give_feedback for many events in a fixed number of queries.

    Args:
        user: The user.

    Returns:
        The ids of the events.
    """
    if not _active(user):
        return set()
    admin = user.has_perm("competition.change_event")
    if admin and user.has_perm(ALL_CATEGORIES):
        return None
    observed = current_invited_as(user, InvitedReferee.Role.OBSERVER)
    events = set(_headed(user).values_list("event_id", flat=True)) | set(
        observed.values_list("invitation__competition__event", flat=True)
    )
    if admin:
        events |= set(_administered(user).values_list("event_id", flat=True))
    return events


def has_begun(competition: Competition) -> bool:
    """Tell whether the day of the competition has come."""
    return timezone.localdate(competition.start) <= timezone.localdate()


def assessable_referees(competition: Competition, user: User) -> QuerySet[Referee]:
    """List the referees the user may give feedback on at the competition.

    Args:
        competition: The competition.
        user: The user giving the feedback.

    Returns:
        The referees invited to it who referee there, without the user.
    """
    latest = (
        Invitation.objects.filter(competition=competition, sent__isnull=False)
        .order_by("-sent")
        .values("pk")[:1]
    )
    others = InvitedReferee.objects.filter(
        invitation=Subquery(latest), role__in=NOT_REFEREEING
    )
    applications = Application.objects.filter(
        competition=competition,
        status__in=(Application.Status.INVITED, Application.Status.PARTICIPATED),
    ).exclude(pk__in=others.values("application"))
    return (
        Referee.objects.filter(pk__in=applications.values("user"))
        .exclude(user=user)
        .select_related("user")
        .order_by("user__last_name", "user__first_name", "pk")
    )


def _running(now: timezone.datetime) -> Exists:
    """Whether the event of a feedback entry has not ended yet."""
    days = Competition.objects.annotate(
        ends=ExpressionWrapper(F("start") + F("duration"), DateTimeField())
    )
    return Exists(
        days.filter(event=OuterRef("competition__event")).filter(
            Q(ends__gt=now) | Q(event__end__gt=now)
        )
    )


def visible_feedback(user: User) -> QuerySet[ContestFeedback]:
    """The feedback the user may read, the latest first.

    Args:
        user: The user.

    Returns:
        The entries, filtered in the database.
    """
    if not _active(user):
        return ContestFeedback.objects.none()
    entries = ContestFeedback.objects.exclude(
        competition__event__status=Event.Status.DELETED
    ).select_related("competition__event", "referee__user", "author")
    sees_all = user.has_perm(grades.GRADE_ALL_EVENTS) or (
        user.has_perm("competition.change_event") and user.has_perm(ALL_CATEGORIES)
    )
    if not sees_all:
        observed = current_invited_as(user, InvitedReferee.Role.OBSERVER)
        roles = (
            Q(author=user)
            | Q(referee__user=user)
            | Q(competition__event__in=_headed(user).values("event"))
            | Q(
                competition__event__in=observed.values("invitation__competition__event")
            )
        )
        if user.has_perm("competition.change_event"):
            roles |= Q(competition__event__in=_administered(user).values("event"))
        entries = entries.filter(roles)
    # Their own feedback only once the event is over.
    return entries.annotate(running=_running(timezone.now())).exclude(
        referee__user=user, running=True
    )


def can_change_feedback(user: User, feedback: ContestFeedback) -> bool:
    """Tell whether the user may change the entry.

    Args:
        user: The user.
        feedback: An entry the user can read.

    Returns:
        True for its author within the edit window and for those who may
        change locked records, never for the assessed referee.
    """
    if not _active(user) or feedback.referee.user_id == user.pk:
        return False
    if user.has_perm(grades.EDIT_LOCKED):
        return True
    window_open = feedback.created > timezone.now() - grades.EDIT_WINDOW
    return feedback.author_id == user.pk and window_open
