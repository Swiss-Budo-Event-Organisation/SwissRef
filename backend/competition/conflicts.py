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


def overlapping_appointments(
    competition: Competition, referees: Iterable[Referee]
) -> list[dict]:
    """
    The referees with another appointment at the time of the competition,
    by name, each with their overlapping appointments by start.
    """
    pks = {referee.pk for referee in referees}
    if not pks:
        return []
    end = competition.start + competition.duration
    applications = (
        Application.objects.filter(user__in=pks, status__in=CONFLICTING)
        .exclude(competition=competition)
        .exclude(competition__event__status=Event.Status.DELETED)
        .annotate(
            competition_end=ExpressionWrapper(
                F("competition__start") + F("competition__duration"),
                output_field=DateTimeField(),
            )
        )
        # Touching ends are no overlap: one may follow the other.
        .filter(competition__start__lt=end, competition_end__gt=competition.start)
        .select_related("user__user", "competition__event")
        .order_by("competition__start", "pk")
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
        other = application.competition
        entry["appointments"].append(
            {
                "competition": other.pk,
                "event": other.event_id,
                "event_name": other.event.name,
                "start": other.start,
                "end": other.start + other.duration,
                "status": application.status,
                "status_display": application.get_status_display(),
            }
        )
    return sorted(conflicts.values(), key=lambda entry: entry["name"].casefold())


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

    def __init__(self, conflicts: list[dict]):
        super().__init__()
        # Kept as they are, so the frontend gets numbers and dates.
        self.detail = {
            "detail": self.detail,
            "code": self.default_code,
            "conflicts": conflicts,
        }
