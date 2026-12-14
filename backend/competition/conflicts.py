"""
Overlapping appointments of the referees of an invitation.

A referee who is selected for, invited to or took part in another
competition whose time overlaps the one they are invited to has a
conflicting appointment. The invitor is told before the invitation is saved
or sent and may go ahead once they acknowledged the conflicts (see
InvitationFormSerializer).

Applied, not selected, declined and cancelled applications are no
appointment. A no show is none either: the referee wasn't there.
Competitions of deleted events are left out.
"""

from collections.abc import Iterable

from django.db.models import DateTimeField
from django.db.models import ExpressionWrapper
from django.db.models import F
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException

from competition.models import Application
from competition.models import Competition
from competition.models import Event
from referee.models import Referee

Status = Application.Status

# The statuses that keep a referee busy for the time of the competition.
CONFLICTING = (Status.SELECTED, Status.INVITED, Status.PARTICIPATED)


def _appointment(application: Application) -> dict:
    """Describe the appointment of an application.

    Args:
        application: The application of another competition.

    Returns:
        The competition, event, times and status.
    """
    other = application.competition
    return {
        "competition": other.pk,
        "event": other.event_id,
        "event_name": other.event.name,
        "start": other.start,
        "end": other.start + other.duration,
        "status": application.status,
        "status_display": application.get_status_display(),
    }


def _appointments(referees: Iterable[Referee]) -> QuerySet[Application]:
    """The appointments of the referees: their conflicting applications."""
    return (
        Application.objects.filter(
            user__in={referee.pk for referee in referees}, status__in=CONFLICTING
        )
        .exclude(competition__event__status=Event.Status.DELETED)
        .annotate(
            competition_end=ExpressionWrapper(
                F("competition__start") + F("competition__duration"),
                output_field=DateTimeField(),
            )
        )
        .select_related("user__user", "competition__event")
        .order_by("competition__start", "pk")
    )


def overlapping_appointments(
    competition: Competition, referees: Iterable[Referee]
) -> list[dict]:
    """Find the referees who have another appointment at the competition's time.

    Args:
        competition: The competition.
        referees: The referees to check.

    Returns:
        The referees with another appointment, by name, each with the
        overlapping appointments by start.
    """
    referees = list(referees)
    if not referees:
        return []
    end = competition.start + competition.duration
    applications = (
        _appointments(referees)
        .exclude(competition=competition)
        # Touching ends are no overlap: one may follow the other.
        .filter(competition__start__lt=end, competition_end__gt=competition.start)
    )
    conflicts: dict[int, dict] = {}
    for application in applications:
        entry = conflicts.setdefault(
            application.user_id,
            {
                "referee": application.user_id,
                "name": application.user.name,
                "appointments": [],
            },
        )
        entry["appointments"].append(_appointment(application))
    return sorted(conflicts.values(), key=lambda entry: entry["name"].casefold())


def appointments_outside(
    competitions: Iterable[Competition], referees: Iterable[Referee]
) -> dict[int, dict[int, dict]]:
    """Find the appointments that overlap competitions, outside them.

    It takes one query for all competitions, where overlapping_appointments
    takes one for each.

    Args:
        competitions: The competitions to check.
        referees: The referees to check.

    Returns:
        The appointments in other competitions, by referee id and then
        competition id.
    """
    competitions = list(competitions)
    referees = list(referees)
    if not competitions or not referees:
        return {}
    spans = [(c.start, c.start + c.duration) for c in competitions]
    applications = (
        _appointments(referees)
        .exclude(competition__in=[c.pk for c in competitions])
        .filter(
            competition__start__lt=max(end for _, end in spans),
            competition_end__gt=min(start for start, _ in spans),
        )
    )
    found: dict[int, dict[int, dict]] = {}
    for application in applications:
        other = application.competition
        other_end = other.start + other.duration
        if any(other.start < end and other_end > start for start, end in spans):
            found.setdefault(application.user_id, {})[other.pk] = _appointment(
                application
            )
    return found


class InvitationConflicts(APIException):
    """
    Refuses the invitation until the invitor acknowledges the overlapping
    appointments, which it lists under `conflicts`.
    """

    status_code = status.HTTP_409_CONFLICT
    default_detail = _(
        "Some referees already have an appointment at the same time. "
        "Confirm to go ahead anyway."
    )
    default_code = "invitation_conflicts"

    def __init__(self, conflicts: list[dict]) -> None:
        """Keep the conflicts in the error's detail.

        Args:
            conflicts: The overlapping appointments to report.
        """
        super().__init__()
        # Kept as they are, so the frontend gets numbers and dates.
        self.detail = {
            "detail": self.detail,
            "code": self.default_code,
            "conflicts": conflicts,
        }
