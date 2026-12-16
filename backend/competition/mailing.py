"""
E-mails to users and further addresses, written by the admins and observers
of a category and the staff members.

The e-mail is not saved: it is handed to the background task that sends mails
(`accounts.tasks.send_plain_mail`), which sends each recipient their own mail,
so that nobody sees the others' addresses and one failing address does not
lose the others. For that reason the audit log has nothing to record either.
"""

from __future__ import annotations

from collections.abc import Iterable

from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count
from django.db.models import Prefetch
from django.db.models import Q
from django.db.models import QuerySet
from django.utils.translation import gettext as _

from accounts.permissions import SEND_EMAIL
from accounts.users import display_name
from referee.models import Examination
from referee.models import RefereeLicense
from referee.models import highest_license
from referee.models import linked_licenses

#: The most recipients (users and further addresses) of one e-mail.
MAX_RECIPIENTS = 500


def can_send(user: User) -> bool:
    """Tell whether the user may write e-mails to other users.

    That takes the send e-mail permission (see accounts.permissions), which
    the admin and observer groups of the categories grant, and superusers
    have.

    Args:
        user: The user.

    Returns:
        True if the user may.
    """
    return bool(user and user.is_authenticated and user.has_perm(SEND_EMAIL))


def mailable_users() -> QuerySet[User]:
    """The users an e-mail may go to.

    Active users with an address, except deleted accounts and those who chose
    to be hidden.

    Returns:
        The users, by name.
    """
    return (
        User.objects.filter(is_active=True)
        .exclude(email="")
        .exclude(Q(account__deleted=True) | Q(account__hidden=True))
        .order_by("last_name", "first_name", "username")
    )


def groups_with_members() -> list[dict]:
    """The user groups with the number of users an e-mail may go to.

    Returns:
        The id, name and number of users of each group.
    """
    groups = Group.objects.annotate(
        count=Count("user", filter=Q(user__in=mailable_users()), distinct=True)
    ).order_by("name")
    return [{"id": g.pk, "name": g.name, "count": g.count} for g in groups]


def users_for(groups: Iterable[int] = (), licenses: Iterable[int] = ()) -> list[dict]:
    """List the users an e-mail may go to, optionally narrowed down.

    Args:
        groups: Only members of one of these user groups, all if empty.
        licenses: Only users whose current license, the highest they passed,
            is one of these, all if empty.

    Returns:
        The id, name and current license (id and name, or None) of each user.
    """
    groups = list(groups)
    wanted = set(licenses)
    users = mailable_users().prefetch_related(
        Prefetch(
            "referee__exams",
            queryset=Examination.objects.filter(passed=True),
            to_attr="passed_exam_list",
        )
    )
    if groups:
        users = users.filter(groups__in=groups).distinct()
    all_licenses = linked_licenses()
    result = []
    for user in users.select_related("referee"):
        referee = getattr(user, "referee", None)
        exams = getattr(referee, "passed_exam_list", [])
        current: RefereeLicense | None = highest_license(
            all_licenses[exam.license_id] for exam in exams
        )
        if wanted and (current is None or current.pk not in wanted):
            continue
        result.append(
            {
                "id": user.pk,
                "name": display_name(user),
                "license": {"id": current.pk, "name": current.name}
                if current
                else None,
            }
        )
    return result


def addresses(users: Iterable[User], emails: Iterable[str]) -> list[str]:
    """The addresses an e-mail goes to, each once.

    Args:
        users: The users to write to.
        emails: Further addresses.

    Returns:
        The users' addresses, then the further ones that are not among them.
        Addresses that differ only in case count as the same.
    """
    seen = set()
    result = []
    for address in [user.email for user in users] + list(emails):
        address = address.strip()
        if address and address.lower() not in seen:
            seen.add(address.lower())
            result.append(address)
    return result


def send(
    sender: User,
    subject: str,
    body: str,
    users: Iterable[User] = (),
    emails: Iterable[str] = (),
) -> int:
    """Send an e-mail to users and further addresses in the background.

    The sending is queued for when the request's changes are saved. Each
    recipient gets their own e-mail, which names the sender and answers to
    them. Nothing is saved.

    Args:
        sender: The user who writes the e-mail.
        subject: The subject line.
        body: The text.
        users: The users to write to.
        emails: Further addresses.

    Returns:
        The number of recipients.
    """
    from accounts.tasks import send_plain_mail

    to = addresses(users, emails)
    if not to:
        return 0
    text = f"{body.rstrip()}\n\n-- \n" + _("Sent by %(name)s through SwissRef.") % {
        "name": display_name(sender)
    }
    reply_to = [sender.email] if sender.email else []
    transaction.on_commit(
        lambda: send_plain_mail.delay(subject, text, to, reply_to=reply_to)
    )
    return len(to)
