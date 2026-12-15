"""
The overview a user sees after logging in (issue #19): their upcoming
invitations, their most recent participation, what is due from them, the
upcoming birthdays of other users and the upcoming competitions that still
lack referees.

Everything is about the user who asks; nothing here is more than they may
see elsewhere: birthdays only of users who share their date of birth and
are listed, open attendance only of the competitions they are the head
referee of, invitations to send only of the competitions they invite.
"""

from datetime import date
from datetime import timedelta

from django.contrib.auth.models import User
from django.db.models import Count
from django.db.models import Exists
from django.db.models import F
from django.db.models import OuterRef
from django.db.models import Q
from django.db.models import QuerySet
from django.utils import timezone

from accounts.models import pending_users
from accounts.permissions import can_view_pending
from accounts.users import display_name
from competition.invitations import with_head_referee_user
from competition.models import Application
from competition.models import Competition
from competition.models import Event
from competition.models import Expense
from competition.models import Invitation
from competition.past_events import open_competitions

# How many days ahead birthdays are shown, today included.
BIRTHDAY_DAYS = 14
# An invitation is due once registration has closed, or this many days
# before the competition at the latest.
INVITATION_DUE_DAYS = 14
# How many competitions still lacking referees are shown, the soonest first.
MISSING_REFEREES_LIMIT = 5

# The applications that may still fill a referee's place.
ACTIVE_STATUSES = (
    Application.Status.APPLIED,
    Application.Status.SELECTED,
    Application.Status.INVITED,
)


def _competition(competition: Competition) -> dict:
    """What the dashboard shows of a competition and its event."""
    event = competition.event
    return {
        "competition": competition.pk,
        "event": event.pk,
        "name": event.name,
        "start": competition.start,
        "location": event.location.name,
    }


def _own_applications(user: User) -> QuerySet[Application]:
    """Give the applications of the user's referee profile, without deleted events.

    Args:
        user: The user.

    Returns:
        The applications.
    """
    return Application.objects.filter(user__user=user).exclude(
        competition__event__status=Event.Status.DELETED
    )


def upcoming_invitations(user: User) -> list[dict]:
    """The competitions still to come that the user is invited to, the soonest first."""
    applications = (
        _own_applications(user)
        .filter(
            status=Application.Status.INVITED, competition__start__gte=timezone.now()
        )
        .select_related("competition__event__location")
        .order_by("competition__start", "pk")
    )
    return [{"application": a.pk, **_competition(a.competition)} for a in applications]


def last_participation(user: User) -> dict | None:
    """The competition the user took part in last, if any."""
    application = (
        _own_applications(user)
        .filter(status=Application.Status.PARTICIPATED)
        .select_related("competition__event__location")
        .order_by("-competition__start", "-pk")
        .first()
    )
    if application is None:
        return None
    return {"application": application.pk, **_competition(application.competition)}


def invitations_to_send(user: User) -> QuerySet[Competition]:
    """List the competitions whose invitation is due but not sent.

    They are still to come and invited by the user: registration has closed
    or the competition starts within INVITATION_DUE_DAYS.

    Args:
        user: The invitor.

    Returns:
        The competitions.
    """
    now = timezone.now()
    sent = Invitation.objects.filter(competition=OuterRef("pk"), sent__isnull=False)
    due = (
        Q(application=False)
        | Q(application_close__lte=now)
        | Q(start__lte=now + timedelta(days=INVITATION_DUE_DAYS))
    )
    return (
        Competition.objects.filter(invitor__user=user, start__gte=now)
        .filter(event__status=Event.Status.ACTIVE)
        .filter(due)
        .exclude(Exists(sent))
        .select_related("event__location")
        .order_by("start", "pk")
    )


def expenses_to_confirm(user: User) -> list[dict]:
    """List the events whose expenses the user is asked to confirm."""
    rows = (
        Expense.objects.filter(referee__user=user, status=Expense.Status.REQUESTED)
        .exclude(event__status=Event.Status.DELETED)
        .select_related("event")
        .order_by("event__start", "pk")
    )
    return [
        {"event": e.event_id, "name": e.event.name, "start": e.event.start}
        for e in rows
    ]


def expenses_to_review(user: User) -> list[dict]:
    """List the events with changes of expenses for the user to confirm.

    They are the events whose competitions the user invites or is head
    referee of, with the number of referees who changed their expenses.
    """
    competitions = with_head_referee_user(Competition.objects.all()).filter(
        Q(invitor__user=user) | Q(head_referee_user=user)
    )
    events = (
        Event.objects.filter(
            pk__in=competitions.values("event_id"),
            expenses__status=Expense.Status.REFEREE_CHANGED,
        )
        .exclude(status=Event.Status.DELETED)
        .annotate(changed=Count("expenses"))
        .order_by("start", "pk")
    )
    return [{"event": e.pk, "name": e.name, "changed": e.changed} for e in events]


def due_actions(user: User) -> dict:
    """What is waiting for the user to act on."""
    attendance = open_competitions(user, only_own=True).select_related(
        "event__location"
    )
    return {
        "open_attendance": [_competition(c) for c in attendance],
        "invitations_to_send": [_competition(c) for c in invitations_to_send(user)],
        "expenses_to_confirm": expenses_to_confirm(user),
        "expenses_to_review": expenses_to_review(user),
        "pending_accounts": (
            pending_users().count() if can_view_pending(user) else None
        ),
    }


def next_birthday(dob: date, today: date) -> date:
    """Find the next birthday.

    The birthday on 29 February counts as 28 February in other years.

    Args:
        dob: The date of birth.
        today: The current date.

    Returns:
        The next birthday on or after today.
    """
    for year in (today.year, today.year + 1):
        try:
            birthday = dob.replace(year=year)
        except ValueError:
            birthday = date(year, 2, 28)
        if birthday >= today:
            return birthday
    raise AssertionError("unreachable")  # pragma: no cover


def upcoming_birthdays(users: QuerySet[User], today: date) -> list[dict]:
    """List the coming birthdays.

    Only users who share their date of birth are listed, and only the day is
    shown, not the age.

    Args:
        users: The users to look at.
        today: The current date.

    Returns:
        The birthdays within BIRTHDAY_DAYS, the soonest first.
    """
    shared = users.filter(
        referee__share_dob=True, referee__dob__isnull=False
    ).select_related("referee")
    last = today + timedelta(days=BIRTHDAY_DAYS - 1)
    birthdays = []
    for user in shared:
        birthday = next_birthday(user.referee.dob, today)
        if birthday <= last:
            birthdays.append(
                {"user": user.pk, "name": display_name(user), "date": birthday}
            )
    return sorted(birthdays, key=lambda b: (b["date"], b["name"]))


def missing_referees(user: User) -> list[dict]:
    """List the competitions that still need referees.

    These are the competitions still to come of active events that have fewer
    applications in the running (applied, selected or invited) than referees
    they need.

    Args:
        user: The user, to tell whether they applied.

    Returns:
        The competitions, the soonest first, with whether the user applied.
    """
    competitions = (
        Competition.objects.filter(
            start__gte=timezone.now(),
            event__status=Event.Status.ACTIVE,
            referees__gt=0,
        )
        .annotate(
            candidates=Count(
                "applications",
                filter=Q(applications__status__in=ACTIVE_STATUSES),
            )
        )
        .filter(candidates__lt=F("referees"))
        .select_related("event__location")
        .order_by("start", "pk")[:MISSING_REFEREES_LIMIT]
    )
    applied = set(
        Application.objects.filter(
            user__user=user, competition__in=[c.pk for c in competitions]
        ).values_list("competition", flat=True)
    )
    return [
        {
            **_competition(c),
            "referees": c.referees,
            "candidates": c.candidates,
            "applied": c.pk in applied,
            "registration_open": c.registration_open(),
        }
        for c in competitions
    ]
