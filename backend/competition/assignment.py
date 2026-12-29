"""
Assigning referees to several competitions at once.

On team competition weekends many competitions take place on the same
day. The assignment grid shows all of them together, with the referees who
applied (or are assigned already) in rows and the competitions in columns,
so that the invitor puts nobody into two competitions by accident.

Saving the grid only prepares the invitations, it sends nothing: the
picked referees become selected (as when saving the invitation of a
competition) and the invitor then goes through the invitation page of each
competition. A competition that has a draft or a sent invitation keeps it
as starting point: the pick changes the draft instead, with the roles and
travel groups of those who stay.
"""

from __future__ import annotations

from collections.abc import Iterable
from collections.abc import Mapping
from datetime import date
from datetime import timedelta
from typing import TYPE_CHECKING

from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Count
from django.db.models import Max
from django.db.models import OuterRef
from django.db.models import Q
from django.db.models import QuerySet
from django.db.models import Subquery
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

from competition.conflicts import appointments_outside
from competition.invitations import INVITE_ANY
from competition.invitations import _applications
from competition.invitations import _update_statuses
from competition.invitations import draft
from competition.invitations import latest_sent
from competition.invitations import locked_referees
from competition.invitations import referee_licenses
from competition.invitations import referee_places
from competition.invitations import save_invitation
from competition.models import Application
from competition.models import Competition
from competition.models import Event
from competition.models import Invitation
from competition.models import InvitedReferee
from referee.models import Referee

if TYPE_CHECKING:
    from django.contrib.auth.models import User

Status = Application.Status
Role = InvitedReferee.Role

# Statuses of the events whose competitions can be assigned. Archived and
# deleted events are read only or gone.
OPEN_EVENTS = (Event.Status.ACTIVE, Event.Status.HIDDEN, Event.Status.PREVIEW)


def _source(competition: Competition) -> Invitation | None:
    """The invitation the pick starts from: the draft, else the one sent last."""
    return draft(competition) or latest_sent(competition)


def current_picks(competition: Competition) -> dict[int, str]:
    """Find the referees the invitor picked for the competition.

    These are the referees of the draft or the invitation sent last, or,
    while there is none, the selected and invited applications.

    Args:
        competition: The competition.

    Returns:
        The role of each referee, by referee id.
    """
    source = _source(competition)
    if source is not None:
        return {
            row.application.user_id: row.role
            for row in source.invited_referees.select_related("application")
        }
    return {
        user_id: Role.REFEREE
        for user_id in competition.applications.filter(
            status__in=(Status.SELECTED, Status.INVITED)
        ).values_list("user_id", flat=True)
    }


def can_assign(user: User) -> bool:
    """Tell whether the user may use the assignment page.

    Staff members may, and invitors of a competition that has not taken
    place yet.

    Args:
        user: The user.

    Returns:
        True if the user may.
    """
    from django.utils import timezone

    if not user.is_authenticated or not user.is_active:
        return False
    if user.has_perm(INVITE_ANY):
        return True
    return Competition.objects.filter(
        invitor__user=user,
        event__status__in=OPEN_EVENTS,
        start__date__gte=timezone.localdate(),
    ).exists()


def assignable_referees() -> QuerySet[Referee]:
    """The referees to offer for the grid: active, not hidden or deleted."""
    return (
        Referee.objects.filter(user__is_active=True)
        .exclude(user__account__hidden=True)
        .exclude(user__account__deleted=True)
        .select_related("user")
    )


def groups_with_members() -> list[dict]:
    """The user groups with the number of referees they would add to the grid."""
    groups = Group.objects.annotate(
        count=Count(
            "user",
            filter=Q(user__is_active=True, user__referee__isnull=False)
            & ~Q(user__account__hidden=True)
            & ~Q(user__account__deleted=True),
            distinct=True,
        )
    ).order_by("name")
    return [{"id": g.pk, "name": g.name, "count": g.count} for g in groups]


def group_members(groups: Iterable[int]) -> set[int]:
    """The ids of the referees in any of the groups."""
    return set(
        assignable_referees()
        .filter(user__groups__in=list(groups))
        .values_list("pk", flat=True)
    )


DEFAULT_DAYS = 30

# The most competitions the grid shows at once.
MAX_GRID_COMPETITIONS = 10


def assignable_competitions(
    user: User, start: date | None = None, end: date | None = None
) -> list[Competition]:
    """List the competitions the user may invite for.

    Args:
        user: The user.
        start: The first day. Defaults to today.
        end: The last day, included. Defaults to the competitions of the next
            DEFAULT_DAYS days after `start`.

    Returns:
        The competitions that start in the period, ordered by start.
    """
    from django.utils import timezone

    if start is None:
        start = timezone.localdate()
    if end is None:
        end = start + timedelta(days=DEFAULT_DAYS)
    competitions = (
        Competition.objects.filter(
            event__status__in=OPEN_EVENTS, start__date__gte=start, start__date__lte=end
        )
        .select_related("event__location", "invitor__user")
        .prefetch_related("category")
    )
    # The same rule as can_invite, decided by the database.
    if not user.is_authenticated or not user.is_active:
        return []
    if not user.has_perm(INVITE_ANY):
        competitions = competitions.filter(invitor__user=user)
    return list(competitions.order_by("start", "pk"))


def _newest_invitations(
    ids: list[int],
) -> tuple[dict[int, Invitation], dict[int, Invitation]]:
    """Find the newest invitations of the competitions in one query.

    Args:
        ids: The ids of the competitions.

    Returns:
        The newest draft and the invitation sent last, both by competition id.
    """
    newest = Invitation.objects.filter(competition=OuterRef("competition"))
    newest_sent = newest.filter(sent__isnull=False).order_by("-sent").values("pk")[:1]
    newest_draft = (
        newest.filter(sent__isnull=True).order_by("-created").values("pk")[:1]
    )
    latest: dict[int, Invitation] = {}
    drafts: dict[int, Invitation] = {}
    for invitation in Invitation.objects.filter(competition__in=ids).filter(
        Q(sent__isnull=False, pk=Subquery(newest_sent))
        | Q(sent__isnull=True, pk=Subquery(newest_draft))
    ):
        (drafts if invitation.sent is None else latest)[invitation.competition_id] = (
            invitation
        )
    return drafts, latest


def _picks(
    ids: list[int], drafts: dict[int, Invitation], latest: dict[int, Invitation]
) -> dict[int, dict[int, str]]:
    """Find what current_picks finds for each competition, in two queries.

    These are the referees of the draft or else of the invitation sent last
    with their role, and while there is none, those with a selected or
    invited application.

    Args:
        ids: The ids of the competitions.
        drafts: The newest drafts by competition id.
        latest: The invitations sent last by competition id.

    Returns:
        The role of each picked referee, by referee id, for each competition
        id.
    """
    source = {pk: drafts.get(pk) or latest.get(pk) for pk in ids}
    picks: dict[int, dict[int, str]] = {pk: {} for pk in ids}
    by_invitation = {i.pk: pk for pk, i in source.items() if i is not None}
    for invitation, user, role in InvitedReferee.objects.filter(
        invitation__in=list(by_invitation)
    ).values_list("invitation", "application__user", "role"):
        picks[by_invitation[invitation]][user] = role
    without = [pk for pk in ids if source[pk] is None]
    for competition, user in Application.objects.filter(
        competition__in=without, status__in=(Status.SELECTED, Status.INVITED)
    ).values_list("competition", "user"):
        picks[competition][user] = Role.REFEREE
    return picks


def _competition_stats(
    competitions: list[Competition],
    invitations: tuple[dict[int, Invitation], dict[int, Invitation]] | None = None,
    picks: dict[int, dict[int, str]] | None = None,
    applied: dict[int, int] | None = None,
) -> dict[int, dict]:
    """Count what the grid shows of each competition, in a constant number of queries.

    Args:
        competitions: The competitions.
        invitations: The newest drafts and invitations. Loaded if not given.
        picks: The picks of each competition. Loaded if not given.
        applied: The number of applications of each competition. Loaded if
            not given.

    Returns:
        For each competition id the number of applications that are not
        cancelled (`applied`), the number of picked referees (`picked`), when
        the invitation went out last (`sent`) and whether a draft exists
        (`has_draft`).
    """
    ids = [c.pk for c in competitions]
    if applied is None:
        applied = dict(
            Application.objects.filter(competition__in=ids)
            .exclude(status=Status.CANCELLED)
            .values_list("competition")
            .annotate(n=Count("pk"))
        )
    drafts, latest = invitations or _newest_invitations(ids)
    if picks is None:
        picks = _picks(ids, drafts, latest)
    stats = {}
    for pk in ids:
        sent = latest.get(pk)
        stats[pk] = {
            "applied": applied.get(pk, 0),
            "picked": len(picks[pk]),
            "sent": sent.sent if sent is not None else None,
            "has_draft": pk in drafts,
        }
    return stats


def _competition_details(competition: Competition) -> dict:
    """Describe a competition for the grid.

    Args:
        competition: The competition.

    Returns:
        Its id, event, location, categories, times, referees needed and
        invitor.
    """
    event = competition.event
    return {
        "id": competition.pk,
        "event": event.pk,
        "event_name": event.name,
        "location": event.location.name,
        "categories": [c.name for c in competition.category.all()],
        "start": competition.start,
        "end": competition.start + competition.duration,
        "needed": competition.referees,
        "invitor": competition.invitor_id,
    }


def _competition_data(competition: Competition, stats: dict) -> dict:
    """Describe a competition with its counts.

    Args:
        competition: The competition.
        stats: Its numbers, see _competition_stats.

    Returns:
        The details and the counts.
    """
    return {
        **_competition_details(competition),
        "applied": stats["applied"],
        "picked": stats["picked"],
        # When the invitation sent last went out, and whether changes wait in
        # a draft.
        "sent": stats["sent"],
        "has_draft": stats["has_draft"],
    }


def competitions_to_choose(competitions: Iterable[Competition]) -> list[dict]:
    """List the competitions to choose from.

    The counts of the grid are left for the competitions that were chosen,
    see assignment_overview.

    Args:
        competitions: The competitions.

    Returns:
        Their details and when the invitation went out last (`sent`).
    """
    competitions = list(competitions)
    sent = dict(
        Invitation.objects.filter(
            competition__in=[c.pk for c in competitions], sent__isnull=False
        )
        .values_list("competition")
        .annotate(last=Max("sent"))
    )
    return [{**_competition_details(c), "sent": sent.get(c.pk)} for c in competitions]


def competitions_overview(
    competitions: Iterable[Competition],
    invitations: tuple[dict[int, Invitation], dict[int, Invitation]] | None = None,
    picks: dict[int, dict[int, str]] | None = None,
    applied: dict[int, int] | None = None,
) -> list[dict]:
    """The competitions as the grid shows them, in a constant number of queries."""
    competitions = list(competitions)
    stats = _competition_stats(competitions, invitations, picks, applied)
    return [_competition_data(c, stats[c.pk]) for c in competitions]


def assignment_overview(
    competitions: Iterable[Competition], extra_referees: Iterable[int] = ()
) -> dict:
    """Describe what the grid shows.

    There is one row per referee who has an application for one of the
    competitions (cancelled ones don't count), is picked for one, or was
    added by the invitor. A row has the referee's application per
    competition, the competitions picked and invited, and the overlapping
    appointments outside the grid.

    Args:
        competitions: The competitions of the grid.
        extra_referees: The ids of referees the invitor added.

    Returns:
        The competitions and the rows.
    """
    competitions = list(competitions)
    ids = {c.pk for c in competitions}
    invitations = _newest_invitations(sorted(ids))
    picks = _picks(sorted(ids), *invitations)
    applications: dict[int, dict[int, Application]] = {}
    for application in Application.objects.filter(competition__in=ids).select_related(
        "user__user"
    ):
        applications.setdefault(application.user_id, {})[application.competition_id] = (
            application
        )
    # The applications that are not cancelled, counted per competition.
    applied: dict[int, int] = {}
    for by_competition in applications.values():
        for competition, application in by_competition.items():
            if application.status != Status.CANCELLED:
                applied[competition] = applied.get(competition, 0) + 1
    sent_invited: dict[int, set[int]] = {}
    sent_by_invitation = {i.pk: pk for pk, i in invitations[1].items()}
    for invitation, user in InvitedReferee.objects.filter(
        invitation__in=list(sent_by_invitation)
    ).values_list("invitation", "application__user"):
        sent_invited.setdefault(sent_by_invitation[invitation], set()).add(user)
    # Competitions whose invitation went out, even to nobody.
    for competition in sent_by_invitation.values():
        sent_invited.setdefault(competition, set())

    row_ids = set(extra_referees)
    row_ids.update(
        referee
        for referee, by_competition in applications.items()
        if any(a.status != Status.CANCELLED for a in by_competition.values())
    )
    for competition_picks in picks.values():
        row_ids.update(competition_picks)
    referees = {
        r.pk: r for r in Referee.objects.filter(pk__in=row_ids).select_related("user")
    }

    # Appointments in competitions outside the grid that overlap one in it.
    outside = appointments_outside(competitions, referees.values())

    licenses = referee_licenses(referees)
    places = referee_places(referees)
    rows = []
    for referee in sorted(referees.values(), key=lambda r: r.name.casefold()):
        own = applications.get(referee.pk, {})
        rows.append(
            {
                "referee": referee.pk,
                "name": referee.name,
                "license": licenses.get(referee.pk),
                "place": places.get(referee.pk),
                "applications": {
                    str(competition): {
                        "id": a.pk,
                        "status": a.status,
                        "status_display": a.get_status_display(),
                    }
                    for competition, a in own.items()
                },
                "picked": [c.pk for c in competitions if referee.pk in picks[c.pk]],
                "invited": [
                    pk for pk, invited in sent_invited.items() if referee.pk in invited
                ],
                "outside_appointments": sorted(
                    outside.get(referee.pk, {}).values(),
                    key=lambda a: (a["start"], a["competition"]),
                ),
            }
        )
    return {
        "competitions": competitions_overview(
            competitions, invitations, picks, applied
        ),
        "referees": rows,
    }


@transaction.atomic
def save_assignment(
    competitions: Iterable[Competition], picks: dict[int, Iterable[int]], user: User
) -> None:
    """Pick the referees for each competition.

    Referees who didn't apply get an application. Referees who applied and
    are no longer picked are back to applied. Where an invitation is a draft
    or was sent already, the change goes into the draft, which keeps the roles
    and travel groups of those who stay.

    Args:
        competitions: The competitions of the grid.
        picks: The ids of the referees for each competition id.
        user: The invitor who picks.

    Raises:
        ValidationError: If referees don't exist or the user may not change
            their application.
    """
    for competition in competitions:
        wanted = set(picks.get(competition.pk, ()))
        referees = {r.pk: r for r in Referee.objects.filter(pk__in=wanted)}
        missing = wanted - set(referees)
        if missing:
            raise ValidationError(
                {
                    "competitions": [
                        _("Unknown referees: %(ids)s.") % {"ids": sorted(missing)}
                    ]
                }
            )
        current = current_picks(competition)
        if wanted == set(current):
            continue
        # Referees who are already picked stay as they are.
        locked = locked_referees(
            competition, [referees[pk] for pk in wanted - set(current)], user
        )
        if locked:
            raise ValidationError(
                {
                    "competitions": [
                        _(
                            "The application of these referees cannot be changed: "
                            "%(names)s."
                        )
                        % {"names": ", ".join(sorted(r.name for r in locked))}
                    ]
                }
            )
        source = _source(competition)
        if source is None:
            _select(competition, [referees[pk] for pk in sorted(wanted)])
        else:
            _change_draft(competition, source, referees, current)


def _select(competition: Competition, referees: list[Referee]) -> None:
    """Select the referees, the others who were selected go back to applied."""
    picked = _applications(competition, referees)
    _update_statuses(
        competition,
        picked,
        selected_status=lambda a: (
            Status.INVITED if a.status == Status.INVITED else Status.SELECTED
        ),
        other_status=Status.APPLIED,
        others=[Status.SELECTED],
    )


def _change_draft(
    competition: Competition,
    source: Invitation,
    referees: Mapping[int, Referee],
    current: dict[int, str],
) -> None:
    """Save the draft with the picked referees, keeping the rest of `source`."""
    travel = {
        row.application.user: row.travel_group
        for row in source.invited_referees.select_related("application__user__user")
        if row.travel_group and row.application.user_id in referees
    }
    invitation = save_invitation(
        competition,
        referees=[
            (referees[pk], current.get(pk, Role.REFEREE)) for pk in sorted(referees)
        ],
        subject=source.subject,
        message=source.message,
        copy_users=source.send_copy.all(),
        copy_emails=source.copy_emails,
        travel_groups=source.travel_groups,
        travel_group_of=travel,
        update_statuses=False,
    )
    # Those picked are selected. Referees who only applied are no worse off for
    # not being picked: they go back to applied, not to not selected, in one
    # change, so that the log shows no status that was never kept.
    _update_statuses(
        competition,
        list(invitation.invited.all()),
        selected_status=lambda a: (
            Status.INVITED if a.status == Status.INVITED else Status.SELECTED
        ),
        other_status=Status.APPLIED,
        others=[Status.SELECTED],
    )
