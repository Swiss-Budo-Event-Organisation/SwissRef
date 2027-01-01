"""
Invitations of referees to a competition.

The invitor of a competition selects referees, whether they applied or not,
and gives each a role: exactly one of them is the head referee, the others
are referees, observers, candidates or exam candidates. Saving the
invitation marks the applications as selected or not selected; sending it
marks them as invited or declined and e-mails every invited referee the list
of everyone invited, grouped by role. An invitor who sends the e-mail from
their own mail program marks the invitation as sent instead: the statuses
change the same way, but no e-mails go out. `email_text` renders the e-mail
to copy for that.

Applications that were cancelled, or belong to a competition that already
took place (participated, no show), are left alone. Only staff members and
superusers may invite cancelled applications again.
"""

from collections import defaultdict
from collections.abc import Callable
from collections.abc import Iterable

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import Count
from django.db.models import Exists
from django.db.models import OuterRef
from django.db.models import QuerySet
from django.db.models import Subquery
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils import translation
from django.utils.translation import gettext_lazy as _

import audit
from accounts.models import user_language
from accounts.users import display_name
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import Competition
from competition.models import Invitation
from competition.models import InvitedReferee
from referee.models import Referee

Status = Application.Status
# What the log entries of an application describe it with.
_AUDIT_RELATED = (
    "competition__event",
    "user__user",
    "accommodation_request__event",
    "accommodation_request__referee__user",
)
Role = InvitedReferee.Role
# What the log entries of an invited referee describe it with.
_ROW_RELATED = (
    "invitation__competition__event",
    "application__competition__event",
    "application__user__user",
)

# The order in which the roles are listed, with the heading of each group.
ROLE_ORDER = [
    Role.HEAD_REFEREE,
    Role.OBSERVER,
    Role.REFEREE,
    Role.EXAM_CANDIDATE,
    Role.SPORT_COMMISSIONER,
    Role.CANDIDATE,
]
ROLE_GROUP_LABELS = {
    Role.HEAD_REFEREE: _("Head referee"),
    Role.OBSERVER: _("Observers"),
    Role.REFEREE: _("Referees"),
    Role.EXAM_CANDIDATE: _("Exam candidates"),
    Role.SPORT_COMMISSIONER: _("Sport commissioners"),
    Role.CANDIDATE: _("Candidates"),
}

# Statuses of the applications an invitor may invite. The invitation leaves
# applications with any other status alone.
MANAGED = frozenset(
    {
        Status.APPLIED,
        Status.SELECTED,
        Status.NOTSELECTED,
        Status.INVITED,
        Status.DECLINED,
    }
)

INVITE_ANY = "competition.invite_any_competition"

# Those who may invite for any competition (the system administrators' group grants it,
# superusers have it) may also invite cancelled applications.
STAFF_MANAGED = MANAGED | {Status.CANCELLED}


def invitable_statuses(user: User | None = None) -> frozenset:
    """The statuses of the applications the user may invite."""
    if user is not None and user.has_perm(INVITE_ANY):
        return STAFF_MANAGED
    return MANAGED


def latest_sent(competition: Competition) -> Invitation | None:
    """Find the invitation sent last for the competition.

    Args:
        competition: The competition.

    Returns:
        The invitation, None if none was sent.
    """
    return competition.invitations.filter(sent__isnull=False).order_by("-sent").first()


def with_has_invitation(applications: QuerySet[Application]) -> QuerySet[Application]:
    """Annotate whether the competition's last invitation invites the application.

    It adds `has_invitation` (see current_invitation) in the same query.

    Args:
        applications: The applications.

    Returns:
        The annotated applications.
    """
    latest = (
        Invitation.objects.filter(
            competition=OuterRef(OuterRef("competition")), sent__isnull=False
        )
        .order_by("-sent")
        .values("pk")[:1]
    )
    return applications.annotate(
        has_invitation=Exists(
            InvitedReferee.objects.filter(
                invitation=Subquery(latest), application=OuterRef("pk")
            )
        )
    )


def current_invitation(application: Application) -> Invitation | None:
    """Find the invitation the application received.

    Referees left out of an update don't see the one sent before.

    Args:
        application: The application.

    Returns:
        The invitation sent last for the application's competition, if it
        invites this application, else None.
    """
    invitation = latest_sent(application.competition)
    if invitation is None or not invitation.invited.filter(pk=application.pk).exists():
        return None
    return invitation


def head_referee(competition: Competition) -> Referee | None:
    """The head referee of the invitation sent last, if one was sent."""
    invitation = latest_sent(competition)
    return invitation.head_referee if invitation is not None else None


def with_head_referee_user(
    competitions: QuerySet[Competition],
) -> QuerySet[Competition]:
    """Annotate the user id of the competitions' head referee.

    It adds `head_referee_user`, taken from the invitation sent last (see
    head_referee), in the same query.

    Args:
        competitions: The competitions.

    Returns:
        The annotated competitions.
    """
    latest = (
        Invitation.objects.filter(
            competition=OuterRef(OuterRef("pk")), sent__isnull=False
        )
        .order_by("-sent")
        .values("pk")[:1]
    )
    head = InvitedReferee.objects.filter(
        invitation=Subquery(latest), role=InvitedReferee.Role.HEAD_REFEREE
    )
    return competitions.annotate(
        head_referee_user=Subquery(head.values("application__user__user")[:1])
    )


def head_referee_user_id(competition: Competition) -> int | None:
    """Give the user id of the competition's head referee.

    It reads the annotation of with_head_referee_user when the competition
    has it.

    Args:
        competition: The competition.

    Returns:
        The user id, None without a head referee.
    """
    if hasattr(competition, "head_referee_user"):
        return competition.head_referee_user
    referee = head_referee(competition)
    return referee.user_id if referee is not None else None


def current_invited_as(user: User, role: str) -> QuerySet[InvitedReferee]:
    """List the user's places with the role in the last invitations.

    It looks at the invitation sent last for each competition. Referees left
    out of an update, or given another role in it, no longer count. Filter it
    further, e.g. by the competition's event.

    Args:
        user: The user.
        role: The role.

    Returns:
        The places of the user in the invitations.
    """
    latest = (
        Invitation.objects.filter(
            competition=OuterRef("invitation__competition"), sent__isnull=False
        )
        .order_by("-sent")
        .values("pk")[:1]
    )
    return InvitedReferee.objects.filter(
        invitation=Subquery(latest), role=role, application__user__user=user
    )


def observer_referees(competition: Competition) -> QuerySet[Referee]:
    """List the referees who may be invited as observers.

    Args:
        competition: The competition.

    Returns:
        The members of the observer group of one of its categories.
    """
    groups = competition.category.values("observers")
    return Referee.objects.filter(user__groups__in=groups).distinct()


def draft(competition: Competition) -> Invitation | None:
    """The invitation that is being prepared and not sent yet."""
    return (
        competition.invitations.filter(sent__isnull=True).order_by("-created").first()
    )


def users_invited_by(user: User) -> set[int]:
    """List the users invited to competitions the user invites.

    Referees left out of an update no longer count as invited.

    Args:
        user: The invitor.

    Returns:
        The ids of the users in the invitation sent last of each of those
        competitions.
    """
    latest = (
        Invitation.objects.filter(
            competition=OuterRef("invitation__competition"), sent__isnull=False
        )
        .order_by("-sent")
        .values("pk")[:1]
    )
    return set(
        InvitedReferee.objects.filter(
            invitation=Subquery(latest),
            invitation__competition__invitor__user=user,
        ).values_list("application__user__user_id", flat=True)
    )


def default_subject(competition: Competition) -> str:
    """Make the default subject of an invitation.

    Args:
        competition: The competition.

    Returns:
        The subject, with the event and the date.
    """
    return f"Invitation: {competition.event.name} ({competition.start:%d.%m.%Y})"


def locked_referees(
    competition: Competition, referees: Iterable[Referee], user: User | None = None
) -> list[Referee]:
    """The referees whose application the user may not invite."""
    pks = {referee.pk for referee in referees}
    return [
        application.user
        for application in competition.applications.filter(user__in=pks)
        .exclude(status__in=invitable_statuses(user))
        .select_related("user__user")
    ]


def _applications(
    competition: Competition, referees: Iterable[Referee]
) -> list[Application]:
    """The application of every referee, created for those who didn't apply.

    The missing applications are created together, with the accommodation
    request the referee made for the event, if any.
    """
    existing = {
        a.user_id: a for a in competition.applications.select_related("user__user")
    }
    missing = [r for r in referees if r.pk not in existing]
    if missing:
        requests: dict[int, AccommodationRequest] = {}
        for request in (
            competition.event.accommodation_requests.filter(referee__in=missing)
            .select_related("event", "referee__user")
            .order_by("pk")
        ):
            requests.setdefault(request.referee_id, request)
        # Saving puts an application behind the referee's others, which
        # creating them together skips.
        placed = dict(
            Application.objects.filter(user__in=missing)
            .values_list("user")
            .annotate(Count("pk"))
        )
        existing.update(
            (application.user_id, application)
            for application in audit.bulk_create(
                Application,
                [
                    Application(
                        user=referee,
                        competition=competition,
                        status=Status.SELECTED,
                        accommodation_request=requests.get(referee.pk),
                        _order=placed.get(referee.pk, 0),
                    )
                    for referee in missing
                ],
            )
        )
    return [existing[referee.pk] for referee in referees]


def _set_statuses(
    applications: Iterable[Application], status_of: Callable[[Application], int]
) -> None:
    """Give the applications their status, with one change for each status.

    Args:
        applications: The applications, which get the new status.
        status_of: Function that gives the status of an application.
    """
    groups: dict[int, list[Application]] = defaultdict(list)
    for application in applications:
        status = status_of(application)
        if application.status != status:
            groups[status].append(application)
        application.status = status
    now = timezone.now()
    for status, group in groups.items():
        audit.bulk_update(
            Application.objects.filter(pk__in=[a.pk for a in group]),
            select_related=_AUDIT_RELATED,
            status=status,
            modified=now,
        )


def _update_statuses(
    competition: Competition,
    invited: Iterable[Application],
    selected_status: Callable[[Application], int],
    other_status: int,
    others: Iterable[int],
) -> list[Application]:
    """Update the statuses of the competition's applications.

    Args:
        competition: The competition.
        invited: The applications that are invited.
        selected_status: Function that gives the status an invited application
            gets.
        other_status: The status of the applications that were not invited.
        others: The statuses of the applications that change to other_status.

    Returns:
        The applications that were not invited and changed to other_status.
    """
    from competition.accommodation import link_requests

    # Who may invite which application is checked before.
    invited_pks = [a.pk for a in invited]
    applications = competition.applications.select_related("user__user")
    selected = list(applications.filter(pk__in=invited_pks, status__in=STAFF_MANAGED))
    _set_statuses(selected, selected_status)
    link_requests(selected)
    unselected = list(
        applications.exclude(pk__in=invited_pks).filter(status__in=others)
    )
    changed = [a for a in unselected if a.status != other_status]
    _set_statuses(unselected, lambda _application: other_status)
    return changed


def _with_roles(
    referees: Iterable[Referee | tuple[Referee, str]],
) -> dict[Referee, str]:
    """The role of every referee, `referee` for those given without one."""
    roles: dict[Referee, str] = {}
    for item in referees:
        referee, role = item if isinstance(item, tuple) else (item, Role.REFEREE)
        roles.setdefault(referee, role)
    return roles


def _set_invited(
    invitation: Invitation, wanted: dict, travel: dict[int, int] | None = None
) -> None:
    """Make the invitation invite the applications.

    Only what changed is touched, so the audit log shows who was added,
    removed or got another role or group, not a delete and create per
    referee.

    Args:
        invitation: The invitation.
        wanted: The role of each application that is invited.
        travel: The travel group of each referee id, if any.
    """
    travel = travel or {}
    existing = {
        row.application_id: row
        for row in invitation.invited_referees.select_related(
            "application__competition__event", "application__user__user"
        )
    }
    for row in existing.values():
        # Known already, so that logging a change doesn't query for it.
        row.invitation = invitation
    keep = {application.pk for application in wanted}
    audit.bulk_delete(
        InvitedReferee.objects.filter(
            pk__in=[row.pk for pk, row in existing.items() if pk not in keep]
        ),
        select_related=_ROW_RELATED,
    )
    # The head referee last: there is only one per invitation.
    changed = [
        (existing[application.pk], role, travel.get(application.user_id))
        for application, role in wanted.items()
        if application.pk in existing
        and (
            existing[application.pk].role != role
            or existing[application.pk].travel_group != travel.get(application.user_id)
        )
    ]
    for head in (False, True):
        rows = []
        for row, role, group in changed:
            if (role == Role.HEAD_REFEREE) == head:
                row.role = role
                row.travel_group = group
                rows.append(row)
        audit.bulk_save(rows, ["role", "travel_group"])
    audit.bulk_create(
        InvitedReferee,
        [
            InvitedReferee(
                invitation=invitation,
                application=application,
                role=role,
                travel_group=travel.get(application.user_id),
            )
            for application, role in wanted.items()
            if application.pk not in existing
        ],
    )


@transaction.atomic(savepoint=False)
def save_invitation(
    competition: Competition,
    referees: Iterable[Referee | tuple[Referee, str]],
    subject: str,
    message: str = "",
    copy_users: Iterable[User] = (),
    copy_emails: Iterable[str] = (),
    travel_groups: int = 0,
    travel_group_of: dict[Referee, int] | None = None,
    update_statuses: bool = True,
    send: bool = False,
    sender: User | None = None,
    email: bool = True,
) -> Invitation:
    """Save the draft of the invitation, and send it if asked to.

    Selected applications become selected, the others not selected. Referees
    who were already invited stay invited until the changed invitation is
    sent. The further recipients get a copy of the e-mail.

    Args:
        competition: The competition.
        referees: The referees, on their own or together with their role
            (`referee` if left out).
        subject: The subject of the e-mail.
        message: The invitor's message.
        copy_users: Users who get a copy.
        copy_emails: Addresses that get a copy.
        travel_groups: The number of travel groups.
        travel_group_of: The travel group of each referee.
        update_statuses: Whether to mark the applications as selected or not
            selected. Left out when the draft is sent right away, which
            gives them their final status.
        send: Whether to send the invitation as it is saved, see
            `send_invitation`. The invitation is saved once, as sent, so the
            audit log shows one entry for it.
        sender: The invitor who sends it.
        email: Whether to e-mail the referees when sending.

    Returns:
        The draft, or the sent invitation.
    """
    roles = _with_roles(referees)

    invitation = draft(competition)
    if invitation is None:
        invitation = Invitation(
            competition=competition, previous_invitation=latest_sent(competition)
        )
    invitation.subject = subject
    invitation.message = message
    invitation.copy_emails = _unique_emails(copy_emails)
    invitation.travel_groups = travel_groups
    if send:
        invitation.sent = timezone.now()
        invitation.sender = sender
        invitation.emailed = email
    invitation.save()
    invitation.send_copy.set(copy_users)

    invited = _applications(competition, roles)
    travel = {r.pk: group for r, group in (travel_group_of or {}).items()}
    _set_invited(invitation, dict(zip(invited, roles.values(), strict=True)), travel)
    if send:
        _after_sending(invitation, sender, email)
        return invitation
    if not update_statuses:
        return invitation
    _update_statuses(
        competition,
        invited,
        selected_status=lambda a: (
            Status.INVITED if a.status == Status.INVITED else Status.SELECTED
        ),
        other_status=Status.NOTSELECTED,
        others=[Status.APPLIED, Status.SELECTED],
    )
    return invitation


@transaction.atomic(savepoint=False)
def send_invitation(
    invitation: Invitation, sender: User | None = None, email: bool = True
) -> Invitation:
    """Send the invitation.

    The invited applications become invited, all others declined. The e-mails
    go out once the changes are saved. Without `email` the invitation is only
    marked as sent, because the invitor sends it from their own mail program.

    Args:
        invitation: The draft to send.
        sender: The invitor.
        email: Whether to e-mail the referees.

    Returns:
        The sent invitation.

    Raises:
        ValueError: If the invitation was sent already.
    """
    if invitation.is_sent:
        raise ValueError(_("This invitation was already sent."))
    invitation.sent = timezone.now()
    invitation.sender = sender
    invitation.emailed = email
    invitation.save(update_fields=["sent", "sender", "emailed", "modified"])
    _after_sending(invitation, sender, email)
    return invitation


def _after_sending(invitation: Invitation, sender: User | None, email: bool) -> None:
    """Do what sending an invitation causes, once it is saved as sent.

    The invited applications become invited, all others declined, the
    referees are told, and their calendar feeds rebuilt.

    Args:
        invitation: The invitation, saved as sent.
        sender: The invitor.
        email: Whether to e-mail the referees.
    """
    competition = invitation.competition
    invited = list(
        invitation.invited.select_related("user__user__account", "competition__event")
    )
    # Those that can be invited are invited now (see _update_statuses).
    newly_invited = [
        a for a in invited if a.status in STAFF_MANAGED or a.status == Status.INVITED
    ]
    declined = _update_statuses(
        competition,
        invited,
        selected_status=lambda a: Status.INVITED,
        other_status=Status.DECLINED,
        others=[Status.APPLIED, Status.SELECTED, Status.NOTSELECTED, Status.INVITED],
    )

    if email:
        from competition.tasks import send_invitation_mails

        transaction.on_commit(lambda: send_invitation_mails.delay(invitation.pk))
    # Push notifications go out either way: the statuses changed.
    from push.tasks import notify_invited
    from push.tasks import notify_status_changed

    invited_ids = [a.pk for a in newly_invited]
    declined_ids = [a.pk for a in declined]
    sender_id = getattr(sender, "pk", None)
    if invited_ids:
        transaction.on_commit(lambda: notify_invited.delay(invited_ids))
    if declined_ids:
        transaction.on_commit(
            lambda: notify_status_changed.delay(declined_ids, sender_id)
        )
    # The calendar feeds of the referees whose status changed.
    from calendars.feed import schedule_rebuild

    referee_ids = {a.user_id for a in [*invited, *declined]}
    schedule_rebuild(
        Referee.objects.filter(pk__in=referee_ids).values_list("user_id", flat=True)
    )


@transaction.atomic
def cancel_application(application: Application) -> None:
    """Withdraw the referee's application.

    It is also taken out of the draft invitation, so that it is not invited
    when that is sent.

    Args:
        application: The application.
    """
    application.status = Status.CANCELLED
    application.save(update_fields=["status", "modified"])
    InvitedReferee.objects.filter(
        application=application, invitation__sent__isnull=True
    ).delete()
    # Imported here: competition.accommodation imports this module.
    from competition.accommodation import drop_if_unused

    drop_if_unused(application.user, application.competition.event)


def _name_key(referee: Referee) -> tuple[str, str, str]:
    """Make the key to sort referees by name.

    Args:
        referee: The referee.

    Returns:
        Last name, first name and name, in lower case.
    """
    return (
        referee.user.last_name.lower(),
        referee.user.first_name.lower(),
        referee.name.lower(),
    )


def _invited_with_roles(invitation: Invitation) -> list[tuple[Referee, str]]:
    """List the referees an invitation invites.

    Args:
        invitation: The invitation.

    Returns:
        Each referee with their role.
    """
    rows = invitation.invited_referees.select_related(
        "application__user__user__account"
    )
    return [(row.application.user, row.role) for row in rows.order_by()]


def _travel_of(invitation: Invitation) -> dict[Referee, int]:
    """The travel group of the invited referees who are in one."""
    rows = invitation.invited_referees.filter(travel_group__isnull=False)
    return {
        row.application.user: row.travel_group
        for row in rows.select_related("application__user").order_by()
    }


def _entry(referee: Referee, travel: dict[Referee, int]) -> dict:
    """Describe a referee as listed in the e-mail.

    The address stays out: users may hide it, so it is looked up in the
    referee list.

    Args:
        referee: The referee.
        travel: The travel group of the referee, if any.

    Returns:
        The name and the travel group.
    """
    group = travel.get(referee)
    label = f"G{group}" if group else ""
    return {
        "referee": referee,
        "name": referee.name,
        "travel_group": label,
        "text": f"{referee.name} ({label})" if label else referee.name,
    }


def grouped_referees(
    invitation: Invitation, travel: dict[Referee, int] | None = None
) -> list[dict]:
    """Group the invited referees by role.

    Args:
        invitation: The invitation.
        travel: The travel group of each referee id, loaded if not given.

    Returns:
        The groups in the order of ROLE_ORDER and by name within each group.
        Roles nobody has are left out.
    """
    if travel is None:
        travel = _travel_of(invitation)
    return _grouped(_invited_with_roles(invitation), travel)


def _grouped(
    referees: Iterable[tuple[Referee, str]], travel: dict[Referee, int] | None = None
) -> list[dict]:
    """Group referees with their roles as grouped_referees does.

    Args:
        referees: The referees with their roles.
        travel: The travel group of each referee id.

    Returns:
        The groups. Each lists its `entries` (see `_entry`) in the order of
        its referees.
    """
    travel = travel or {}
    by_role: dict[str, list[Referee]] = {}
    for referee, role in referees:
        by_role.setdefault(role, []).append(referee)
    groups = []
    for role in ROLE_ORDER:
        if not by_role.get(role):
            continue
        members = sorted(by_role[role], key=_name_key)
        groups.append(
            {
                "role": role.value,
                "label": ROLE_GROUP_LABELS[role],
                "referees": members,
                "entries": [_entry(r, travel) for r in members],
            }
        )
    return groups


def travel_group_lists(groups: list[dict], count: int) -> list[dict]:
    """List the members of each travel group.

    Args:
        groups: The role groups, see `_grouped`.
        count: The number of travel groups.

    Returns:
        The members of each travel group G1 to Gcount that has any, in the
        order of the role groups.
    """
    lists = []
    for number in range(1, count + 1):
        label = f"G{number}"
        names = [
            entry["name"]
            for group in groups
            for entry in group["entries"]
            if entry["travel_group"] == label
        ]
        if names:
            lists.append({"label": label, "referees": names})
    return lists


def invited_referees(invitation: Invitation) -> list[Referee]:
    """The invited referees, the head referee first, then by role and name."""
    return _in_order(grouped_referees(invitation))


def _in_order(groups: list[dict]) -> list[Referee]:
    """List the referees of all groups in order.

    Args:
        groups: The role groups.

    Returns:
        The referees.
    """
    return [referee for group in groups for referee in group["referees"]]


def _unique_emails(emails: Iterable[str]) -> list[str]:
    """The addresses without blanks and repetitions, ignoring case."""
    unique = {}
    for email in emails:
        email = email.strip()
        if email:
            unique.setdefault(email.lower(), email)
    return list(unique.values())


def _user_name(user: User) -> str:
    """Give the name of a user as shown in the e-mails."""
    return display_name(user)


def _missing(referees: Iterable[Referee], copy_users: Iterable[User]) -> list[str]:
    """List who has no e-mail address.

    Args:
        referees: The invited referees.
        copy_users: The users who get a copy.

    Returns:
        The names, without doubles.
    """
    names = [r.name for r in referees if not r.user.email]
    users = [_user_name(u) for u in copy_users if not u.email]
    return names + [name for name in users if name not in names]


def missing_emails(invitation: Invitation) -> list[str]:
    """Invited referees and further recipients who won't get the e-mail."""
    return _missing(invited_referees(invitation), invitation.send_copy.all())


def _recipients(
    referees: Iterable[Referee],
    sender: User | None,
    copy_users: Iterable[User],
    copy_emails: Iterable[str],
) -> list[tuple[str | None, str, str]]:
    """Work out who gets the e-mail.

    These are the invited referees, the sender and the further recipients,
    users or e-mail addresses. Those without an address are left out, and
    nobody is listed twice, ignoring case. Users get the e-mail in their
    language (see accounts.models.user_language), further addresses in the
    sender's.

    Args:
        referees: The invited referees.
        sender: The invitor.
        copy_users: The users who get a copy.
        copy_emails: The addresses that get a copy.

    Returns:
        The name, address and language of everyone.
    """
    candidates: list[tuple[str | None, str, str]] = [
        (r.name, r.user.email, user_language(r.user)) for r in referees
    ]
    users = list(copy_users)
    if sender is not None:
        users.insert(0, sender)
    candidates += [(_user_name(u), u.email, user_language(u)) for u in users]
    sender_language = user_language(sender)
    candidates += [(None, email, sender_language) for email in copy_emails]

    recipients = []
    seen = set()
    for name, email, language in candidates:
        if email and email.lower() not in seen:
            seen.add(email.lower())
            recipients.append((name, email, language))
    return recipients


def _context(
    competition: Competition,
    message: str,
    groups: list[dict],
    is_update: bool,
    recipient: str | None,
    travel_groups: int = 0,
) -> dict:
    """Build the context to render the e-mail with.

    Args:
        competition: The competition.
        message: The invitor's message.
        groups: The invited referees by role.
        is_update: Whether it updates an invitation sent before.
        recipient: The name of the recipient, None for everyone.
        travel_groups: The number of travel groups.

    Returns:
        The context.
    """
    return {
        "recipient": recipient,
        "message": message,
        "event": competition.event,
        "competition": competition,
        "end": competition.start + competition.duration,
        "groups": groups,
        "travel_groups": travel_group_lists(groups, travel_groups),
        "is_update": is_update,
        # For the header of the HTML e-mail, see helper/templates/email/base.html.
        "frontend_url": settings.FRONTEND_URL,
    }


def _invitation_context(invitation: Invitation, recipient: str | None) -> dict:
    """Build the context to render a sent invitation with.

    Args:
        invitation: The invitation.
        recipient: The name of the recipient, None for everyone.

    Returns:
        The context.
    """
    return _context(
        invitation.competition,
        invitation.message,
        grouped_referees(invitation),
        invitation.previous_invitation_id is not None,
        recipient,
        invitation.travel_groups,
    )


def _mail(
    invitation: Invitation, recipient: str, to: str, language: str, reply_to: str | None
) -> EmailMessage:
    """Build the e-mail to one recipient.

    The sender's subject and message stay as written; the rest is in the
    recipient's language.

    Args:
        invitation: The invitation.
        recipient: The name of the recipient.
        to: The address.
        language: The recipient's language.
        reply_to: The address replies go to.

    Returns:
        The e-mail.
    """
    context = _invitation_context(invitation, recipient)
    with translation.override(language):
        text = render_to_string("competition/invitation_email.txt", context)
        html = render_to_string("competition/invitation_email.html", context)
    message = mail.EmailMultiAlternatives(
        subject=invitation.subject,
        body=text,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to],
        reply_to=reply_to,
    )
    message.attach_alternative(html, "text/html")
    return message


def invitation_mails(invitation: Invitation) -> list[mail.EmailMessage]:
    """Build the e-mails of an invitation.

    Every invited referee with an e-mail address gets one, and a copy goes to
    the sender and to the further recipients, users or e-mail addresses.
    Nobody gets the e-mail twice.

    Args:
        invitation: The sent invitation.

    Returns:
        The e-mails.
    """
    sender = invitation.sender
    reply_to = [sender.email] if sender is not None and sender.email else []
    recipients = _recipients(
        invited_referees(invitation),
        sender,
        invitation.send_copy.select_related("account"),
        invitation.copy_emails,
    )
    return [
        _mail(invitation, name, email, language, reply_to)
        for name, email, language in recipients
    ]


def email_text(
    competition: Competition,
    referees: Iterable[Referee | tuple[Referee, str]],
    subject: str,
    message: str = "",
    copy_users: Iterable[User] = (),
    copy_emails: Iterable[str] = (),
    sender: User | None = None,
    is_update: bool | None = None,
    travel_groups: int = 0,
    travel_group_of: dict[Referee, int] | None = None,
) -> dict:
    """Write the e-mail of an invitation to send from one's own mail program.

    Nothing is saved.

    Args:
        competition: The competition.
        referees: The referees, on their own or together with their role.
        subject: The subject.
        message: The invitor's message.
        copy_users: Users who get a copy.
        copy_emails: Addresses that get a copy.
        sender: The invitor.
        is_update: Whether it updates an invitation. Defaults to whether an
            invitation was sent before.
        travel_groups: The number of travel groups.
        travel_group_of: The travel group of each referee.

    Returns:
        The subject, the plain text with the salutation for everyone, the
        addresses of all recipients in the order `invitation_mails` e-mails
        them and the names of those without an address.
    """
    if is_update is None:
        is_update = latest_sent(competition) is not None
    copy_users = list(copy_users)
    groups = _grouped(_with_roles(referees).items(), travel_group_of)
    referees_in_order = _in_order(groups)
    context = _context(competition, message, groups, is_update, None, travel_groups)
    recipients = _recipients(
        referees_in_order, sender, copy_users, _unique_emails(copy_emails)
    )
    return {
        "subject": subject,
        "body": render_to_string("competition/invitation_email.txt", context),
        "recipients": [email for _name, email, _language in recipients],
        "missing_email": _missing(referees_in_order, copy_users),
    }


def invitation_email_text(invitation: Invitation) -> dict:
    """The e-mail of a saved invitation as `email_text` renders it."""
    return email_text(
        invitation.competition,
        _invited_with_roles(invitation),
        invitation.subject,
        invitation.message,
        invitation.send_copy.all(),
        invitation.copy_emails,
        sender=invitation.sender,
        is_update=invitation.previous_invitation_id is not None,
        travel_groups=invitation.travel_groups,
        travel_group_of=_travel_of(invitation),
    )


def _invitation_data(invitation: Invitation | None) -> dict | None:
    """Describe an invitation for the invitation page.

    Args:
        invitation: The invitation, if any.

    Returns:
        Its subject, message, referees, copies, travel groups and times, None
        without an invitation.
    """
    if invitation is None:
        return None
    return {
        "id": invitation.pk,
        "subject": invitation.subject,
        "message": invitation.message,
        "referees": [
            {
                "referee": row.application.user_id,
                "role": row.role,
                "travel_group": row.travel_group,
            }
            for row in invitation.invited_referees.select_related(
                "application"
            ).order_by("pk")
        ],
        "copy_users": [u.pk for u in invitation.send_copy.all()],
        "copy_emails": invitation.copy_emails,
        "travel_groups": invitation.travel_groups,
        "created": invitation.created,
        "modified": invitation.modified,
        "sent": invitation.sent,
        "emailed": invitation.emailed,
    }


def invitation_read_only(competition: Competition) -> dict:
    """Describe the invitation for a viewer of the category.

    That is the draft being prepared and the invitation sent last, each with
    the text and the names of the invited referees by role. The recipients of
    copies and everything about the referees but their names stay out.

    Args:
        competition: The competition.

    Returns:
        The page's data.
    """

    def data(invitation: Invitation | None) -> dict | None:
        if invitation is None:
            return None
        return {
            "subject": invitation.subject,
            "message": invitation.message,
            "sent": invitation.sent,
            "modified": invitation.modified,
            "groups": [
                {
                    "role": group["role"],
                    "label": str(group["label"]),
                    "referees": [entry["text"] for entry in group["entries"]],
                }
                for group in grouped_referees(invitation)
            ],
        }

    event = competition.event
    return {
        "read_only": True,
        "competition": {
            "id": competition.pk,
            "event": event.pk,
            "event_name": event.name,
            "location": event.location.name,
            "start": competition.start,
            "end": competition.start + competition.duration,
        },
        "draft": data(draft(competition)),
        "last_sent": data(latest_sent(competition)),
    }


def received_invitation(
    invitation: Invitation, application: Application | None = None
) -> dict:
    """Describe a sent invitation as its invited referees read it.

    Args:
        invitation: The invitation.
        application: The application of the reader.

    Returns:
        The e-mail without its further recipients, the invited referees
        grouped by role and the role of the application in it.
    """
    competition = invitation.competition
    event = competition.event
    sender = invitation.sender
    role = None
    if application is not None:
        row = invitation.invited_referees.filter(application=application).first()
        role = row.role if row is not None else None
    grouped = grouped_referees(invitation)
    return {
        "subject": invitation.subject,
        "message": invitation.message,
        "sent": invitation.sent,
        "sender": display_name(sender) if sender else None,
        "is_update": invitation.previous_invitation_id is not None,
        "event_name": event.name,
        "location": str(event.location),
        "address": str(event.location.address),
        "start": competition.start,
        "end": competition.start + competition.duration,
        "info": competition.info,
        "role": role,
        "role_display": str(InvitedReferee.Role(role).label) if role else None,
        "groups": [
            {
                "role": group["role"],
                "label": str(group["label"]),
                "referees": [e["text"] for e in group["entries"]],
            }
            for group in grouped
        ],
        "travel_groups": travel_group_lists(grouped, invitation.travel_groups),
    }


def referee_licenses(referees: Iterable[int] | None = None) -> dict[int, dict]:
    """Find the highest license each referee holds.

    Referees without a passed exam are left out.

    Args:
        referees: The ids of the referees to look up. All if empty.

    Returns:
        The name and the level (the number of licenses above it) of the
        license, by referee id, so that the page can sort by it.
    """
    from referee.models import Examination
    from referee.models import highest_license
    from referee.models import linked_licenses

    linked = linked_licenses()
    held: dict[int, list] = {}
    exams = Examination.objects.filter(passed=True)
    if referees is not None:
        exams = exams.filter(candidate__in=list(referees))
    for referee, license in exams.values_list("candidate_id", "license_id"):
        held.setdefault(referee, []).append(linked[license])
    result = {}
    for referee, licenses in held.items():
        best = highest_license(licenses)
        result[referee] = {"name": best.name, "level": best.level}
    return result


def referee_places(referees: Iterable[int] | None = None) -> dict[int, str]:
    """Find the postal code and city of the referees.

    Args:
        referees: The ids of the referees to look up. All if empty.

    Returns:
        The place of each referee who has an address, by referee id.
    """
    found = Referee.objects.filter(address__isnull=False)
    if referees is not None:
        found = found.filter(pk__in=list(referees))
    rows = found.values_list("pk", "address__area_code", "address__city")
    return {pk: f"{code} {city}".strip() for pk, code, city in rows}


def invitation_overview(competition: Competition, user: User | None = None) -> dict:
    """Describe what the invitation page shows.

    That is the competition, the draft (or the invitation sent last as
    starting point), the last sent invitation, all applications and the
    referees who may be observers.

    Args:
        competition: The competition.
        user: The invitor.

    Returns:
        The page's data.
    """
    # Imported here: competition.serializers imports this module.
    from competition.serializers import InvitationApplicationSerializer

    current = draft(competition)
    sent = latest_sent(competition)
    applications = competition.applications.select_related(
        "user__user__account", "accommodation_request__accommodation"
    ).order_by("-status", "created")
    sent_data = _invitation_data(sent)
    if current is not None:
        invitation = _invitation_data(current)
    elif sent_data is not None:
        invitation = {
            **sent_data,
            "id": None,
            "sent": None,
            "emailed": True,
        }
    else:
        invitation = {
            "id": None,
            "subject": default_subject(competition),
            "message": "",
            "referees": [
                {
                    "referee": a.user_id,
                    "role": InvitedReferee.Role.REFEREE.value,
                    "travel_group": None,
                }
                for a in applications
                if a.status in (Application.Status.SELECTED, Application.Status.INVITED)
            ],
            "copy_users": [],
            "copy_emails": [],
            "travel_groups": 0,
            "created": None,
            "modified": None,
            "sent": None,
            "emailed": True,
        }
    event = competition.event
    return {
        "competition": {
            "id": competition.pk,
            "event": event.pk,
            "event_name": event.name,
            "location": event.location.name,
            "start": competition.start,
            "end": competition.start + competition.duration,
            "info": competition.info,
            "invitor": competition.invitor_id,
            "referees": competition.referees,
            "has_accommodation": event.accommodations.exists(),
            "desired_level": competition.desired_level.name,
            "minimum_level": (
                competition.minimum_level.name if competition.minimum_level else None
            ),
        },
        # The highest license of each referee, by referee id.
        "licenses": referee_licenses(),
        # Postal code and city of each referee with an address, by referee id.
        "places": referee_places(),
        "roles": [
            {"value": role.value, "label": str(role.label)} for role in ROLE_ORDER
        ],
        "invitation": invitation,
        "last_sent": sent_data,
        "applications": InvitationApplicationSerializer(
            applications, many=True, context={"invitable": invitable_statuses(user)}
        ).data,
        # Only these may be given the observer role (see observer_referees).
        "observers": sorted(
            observer_referees(competition).values_list("pk", flat=True)
        ),
    }
