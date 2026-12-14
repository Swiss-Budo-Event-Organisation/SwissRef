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

from collections.abc import Iterable

from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Count
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

from accounts.permissions import is_privileged
from competition.conflicts import overlapping_appointments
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
from competition.models import InvitedReferee
from competition.permissions import can_invite
from referee.models import Referee

Status = Application.Status
Role = InvitedReferee.Role

# Statuses of the events whose competitions can be assigned. Archived and
# deleted events are read only or gone.
OPEN_EVENTS = (Event.Status.ACTIVE, Event.Status.HIDDEN, Event.Status.PREVIEW)


def _source(competition: Competition):
    """The invitation the pick starts from: the draft, else the one sent last."""
    return draft(competition) or latest_sent(competition)


def current_picks(competition: Competition) -> dict[int, str]:
    """
    The referees the invitor has picked for the competition, by referee id,
    with their role: those of the draft or the invitation sent last, or,
    while there is none, the selected and invited applications.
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


def can_assign(user) -> bool:
    """
    May the user use the assignment page? Staff members may, and invitors
    of a competition that has not taken place yet.
    """
    from django.utils import timezone

    if not user.is_authenticated or not user.is_active:
        return False
    if is_privileged(user):
        return True
    return Competition.objects.filter(
        invitor__user=user,
        event__status__in=OPEN_EVENTS,
        start__date__gte=timezone.localdate(),
    ).exists()


def assignable_referees():
    """The referees to offer for the grid: active, not hidden or deleted."""
    return (
        Referee.objects.filter(user__is_active=True)
        .exclude(user__account__hidden=True)
        .exclude(user__account__deleted=True)
        .select_related("user")
    )


def groups_with_members() -> list[dict]:
    """The user groups with the number of referees they would add to the grid."""
    return [
        {
            "id": group.pk,
            "name": group.name,
            "count": assignable_referees().filter(user__groups=group).count(),
        }
        for group in Group.objects.order_by("name")
    ]


def group_members(groups: Iterable[int]) -> set[int]:
    """The ids of the referees in any of the groups."""
    return set(
        assignable_referees()
        .filter(user__groups__in=list(groups))
        .values_list("pk", flat=True)
    )


def assignable_competitions(user, day=None) -> list[Competition]:
    """
    The competitions the user may invite for, on the given day or, without
    one, from today on, ordered by start.
    """
    from django.utils import timezone

    competitions = Competition.objects.filter(
        event__status__in=OPEN_EVENTS
    ).select_related("event__location", "invitor__user")
    if day is not None:
        competitions = competitions.filter(start__date=day)
    else:
        competitions = competitions.filter(start__date__gte=timezone.localdate())
    return [c for c in competitions.order_by("start", "pk") if can_invite(user, c)]


def _competition_data(competition: Competition, picks: dict[int, str]) -> dict:
    sent = latest_sent(competition)
    counts = competition.applications.aggregate(
        applied=Count("pk", filter=~Q(status=Status.CANCELLED)),
    )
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
        "applied": counts["applied"],
        "picked": len(picks),
        # When the invitation sent last went out, and whether changes wait in
        # a draft.
        "sent": sent.sent if sent is not None else None,
        "has_draft": draft(competition) is not None,
    }


def assignment_overview(
    competitions: Iterable[Competition], extra_referees: Iterable[int] = ()
) -> dict:
    """
    What the grid shows: the competitions and one row per referee who has
    an application for one of them (cancelled ones don't count), is picked
    for one, or was added by the invitor (`extra_referees`). A row has the
    referee's application per competition, the competitions picked and
    invited, and the overlapping appointments outside the grid.
    """
    competitions = list(competitions)
    ids = {c.pk for c in competitions}
    picks = {c.pk: current_picks(c) for c in competitions}
    applications: dict[int, dict[int, Application]] = {}
    for application in Application.objects.filter(competition__in=ids).select_related(
        "user__user"
    ):
        applications.setdefault(application.user_id, {})[application.competition_id] = (
            application
        )
    sent_invited: dict[int, set[int]] = {}
    for competition in competitions:
        sent = latest_sent(competition)
        if sent is not None:
            sent_invited[competition.pk] = set(
                sent.invited.values_list("user_id", flat=True)
            )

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
    outside: dict[int, dict[int, dict]] = {}
    for competition in competitions:
        for entry in overlapping_appointments(competition, referees.values()):
            found = outside.setdefault(entry["referee"], {})
            for appointment in entry["appointments"]:
                if appointment["competition"] not in ids:
                    found[appointment["competition"]] = appointment

    licenses = referee_licenses()
    places = referee_places()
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
        "competitions": [_competition_data(c, picks[c.pk]) for c in competitions],
        "referees": rows,
    }


@transaction.atomic
def save_assignment(
    competitions: Iterable[Competition], picks: dict[int, Iterable[int]], user
) -> None:
    """
    Pick the referees for each competition (`picks`: competition id to
    referee ids). Referees who didn't apply get an application. Referees who
    applied and are no longer picked are back to applied. Where an
    invitation is a draft or was sent already, the change goes into the
    draft, which keeps the roles and travel groups of those who stay.

    Raises ValidationError for referees that don't exist or whose
    application the user may not change.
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


def _change_draft(competition, source, referees, current) -> None:
    """Save the draft with the picked referees, keeping the rest of `source`."""
    before = {a.pk: a.status for a in competition.applications.all()}
    travel = {
        row.application.user: row.travel_group
        for row in source.invited_referees.select_related("application__user__user")
        if row.travel_group and row.application.user_id in referees
    }
    save_invitation(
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
    )
    # Saving a draft marks everyone left out as not selected. Referees who
    # only applied are no worse off for not being picked.
    for application in competition.applications.filter(
        status=Status.NOTSELECTED
    ).exclude(user__in=referees):
        if before.get(application.pk) in (Status.APPLIED, Status.SELECTED):
            application.status = Status.APPLIED
            application.save(update_fields=["status", "modified"])
