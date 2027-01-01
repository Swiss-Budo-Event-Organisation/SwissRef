"""
Deactivating and deleting accounts (#74).

Deactivated users are approved users who are inactive (User.is_active): they
cannot log in, and staff members may reactivate them. Their details stay.

An account with open orders in the shop cannot be deleted. Anonymising it
removes what the user wrote on their orders.

Deleting an account only marks it deleted (Account.deleted) and deactivates
it: it is left out of the user list and of new invitations, but stays in the
earlier ones. Users with the delete_user permission delete other users, and
every user may delete their own account; both confirm it by typing the
account's name. A monthly task anonymises the accounts deleted more than
ANONYMISE_AFTER_DAYS ago: their name, contact details, address, date of
birth, IBAN and grades are removed, only the exam of their highest license
is kept (its license, date, place, competition and chief examiner), and
earlier invitations show them as "Deleted user". Deactivated accounts are
never anonymised.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta
from typing import TYPE_CHECKING

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

import audit
from accounts.models import ANONYMISE_AFTER_DAYS
from accounts.models import Account
from accounts.users import anonymised_username
from accounts.users import display_name
from calendars.models import CalendarFeed

if TYPE_CHECKING:
    from referee.models import Referee


def open_invited_competitions(user: User) -> list:
    """List the competitions the user invites that block their deletion.

    These are the competitions whose event is neither archived nor deleted:
    someone else has to invite them before the user is deleted.

    Args:
        user: The user to be deleted.

    Returns:
        The competitions the user invites.
    """
    from competition.models import Competition
    from competition.models import Event

    return list(
        Competition.objects.filter(invitor__user=user)
        .exclude(event__status__in=[Event.Status.ARCHIVED, Event.Status.DELETED])
        .select_related("event")
    )


def has_open_orders(user: User) -> bool:
    """Whether the user still has goods to get from the shop."""
    from shop.models import Order

    return Order.objects.filter(user=user, status__in=Order.OPEN).exists()


def confirms(user: User, typed: str) -> bool:
    """Whether the typed text is the name the account is shown by."""
    return bool(typed) and typed.strip() == display_name(user)


def set_active(user: User, active: bool) -> None:
    """Deactivate the user, or reactivate them."""
    if user.is_active != active:
        user.is_active = active
        user.save(update_fields=["is_active"])


@transaction.atomic
def delete_account(user: User, by: User | None = None, notify: bool = True) -> None:
    """Mark the account deleted and deactivate it.

    Their calendar feed is removed at once, so that its link stops working for
    good; after an undone deletion the user can turn on a new one.

    Args:
        user: The account to delete.
        by: The staff member who deleted it, None if the user deleted it
            themselves.
        notify: Whether to tell the user by e-mail.
    """
    from accounts import emails

    try:
        # The user's own instance, so that it shows the change.
        account = user.account
    except Account.DoesNotExist:
        account = Account.objects.create(user=user)
    account.deleted = True
    account.deleted_at = timezone.now()
    account.save(update_fields=["deleted", "deleted_at"])
    set_active(user, False)
    CalendarFeed.objects.filter(user=user).delete()
    if notify and user.email:
        emails.account_deleted(user, by)


@transaction.atomic
def restore_account(user: User) -> None:
    """Undo the deletion of an account that is not anonymised yet."""
    account = user.account
    if account.anonymised is not None:
        raise ValueError("Anonymised accounts cannot be restored.")
    account.deleted = False
    account.deleted_at = None
    account.save(update_fields=["deleted", "deleted_at"])
    set_active(user, True)


@transaction.atomic
def anonymise(user: User) -> None:
    """Remove the personal details of a deleted account.

    This clears the name, the contact details, the address, the date of birth
    and the IBAN. The username becomes "deleted:<id>", and the user can never
    log in again. Their grades are deleted, and only the exam of their
    highest license stays, reduced to its license, date, place, competition
    and chief examiner. Their applications and invitations stay.

    Args:
        user: The deleted account to anonymise.
    """
    from referee.models import Referee

    account = user.account
    if not account.deleted:
        raise ValueError("Only deleted accounts are anonymised.")

    referee = Referee.objects.filter(user=user).first()
    # The changes below would put the details being removed into the log.
    with audit.suppressed():
        _remove_details(user, account, referee)
    # The log of the account goes with its details; one entry stays.
    audit.purge(user, account, *_referee_objects(referee), *_order_objects(user))
    audit.record_anonymised(user, "Anonymised after deletion")


def _referee_objects(referee: Referee) -> list:
    """List what to purge from the log with the referee.

    These are the profile, and what names them in the log of other objects.
    Their invitations and applications stay, but not the log of how they were
    invited and what they applied for, and accommodation requests name them
    too.

    Args:
        referee: The referee profile of the deleted account.

    Returns:
        The objects whose log is purged.
    """
    if referee is None:
        return []
    from competition.models import AccommodationRequest
    from competition.models import Application
    from competition.models import InvitedReferee

    return [
        referee,
        *AccommodationRequest.objects.filter(referee=referee),
        *Application.objects.filter(user=referee),
        *InvitedReferee.objects.filter(application__user=referee),
    ]


def _order_objects(user: User) -> list:
    """List the orders of the user with lines and invoices, to purge from the log.

    Args:
        user: The deleted user.

    Returns:
        The orders, lines and invoices.
    """
    from shop.models import Invoice
    from shop.models import Order
    from shop.models import OrderLine

    return [
        *Order.objects.filter(user=user),
        *OrderLine.objects.filter(order__user=user),
        *Invoice.objects.filter(order__user=user),
    ]


def _remove_details(user: User, account: Account, referee: Referee) -> None:
    """Remove the personal details of the account, its user and referee.

    Args:
        user: The deleted user.
        account: The user's account.
        referee: The user's referee profile, if any.
    """
    from competition.models import ContestFeedback
    from competition.models import Grade
    from helper.models import Address
    from shop.models import Order
    from shop.models import OrderLine

    if referee is not None:
        address = referee.address_id
        referee.address = None
        referee.dob = None
        referee.iban = ""
        referee.phone = ""
        referee.mobile = ""
        referee.judomanager_id = None
        for flag in ("email", "phone", "mobile", "dob", "address"):
            setattr(referee, f"share_{flag}", False)
        referee.save()
        if address is not None:
            Address.objects.delete_unused(address)

    user.first_name = ""
    user.last_name = ""
    user.email = ""
    user.username = anonymised_username(user)
    user.is_active = False
    user.set_unusable_password()
    user.save()

    if referee is not None:
        _reduce_examinations(referee)
    Grade.all_objects.filter(referee__user=user).delete()
    ContestFeedback.all_objects.filter(referee__user=user).delete()
    # The orders stay as accounting records, without what the user wrote.
    OrderLine.objects.filter(order__user=user).update(personalisation="")
    Order.objects.filter(user=user).update(remark="", cancel_reason="")
    EmailAddress.objects.filter(user=user).delete()
    CalendarFeed.objects.filter(user=user).delete()
    Authenticator.objects.filter(user=user).delete()
    user.push_subscriptions.all().delete()

    account.confirmed_email = ""
    account.pending_email = ""
    account.pending_email_sent = None
    account.cycle_contact_id = None
    account.anonymised = timezone.now()
    account.save()


def _reduce_examinations(referee: Referee) -> None:
    """Reduce the referee's exams to the one of their highest license.

    Only the exam of the highest license the referee passed stays (the latest
    one if they passed it more than once), with nothing but the license, the
    date, the place, the competition and the chief examiner. The other exams
    are deleted, and so are the grades and notes (see anonymise).

    Args:
        referee: The referee profile of the deleted account.
    """
    from helper.models import Address
    from referee.models import highest_license

    exams = list(
        referee.exams.filter(passed=True)
        .select_related("license__parent")
        .order_by("-date", "-pk")
    )
    highest = highest_license(exam.license for exam in exams)
    kept = next((exam for exam in exams if exam.license == highest), None)
    # Deleted exams go too.
    others = referee.exams(manager="all_objects").all()
    if kept is not None:
        others = others.exclude(pk=kept.pk)
    addresses = set(others.exclude(address=None).values_list("address_id", flat=True))
    others.delete()
    if kept is not None:
        kept.grade = None
        kept.save(update_fields=["grade"])
    for address in addresses:
        Address.objects.delete_unused(address)


def due_for_anonymisation() -> QuerySet[User]:
    """Deleted accounts not anonymised yet, deleted ANONYMISE_AFTER_DAYS ago or more."""
    return User.objects.filter(
        account__deleted=True,
        account__anonymised=None,
        account__deleted_at__lte=timezone.now() - timedelta(days=ANONYMISE_AFTER_DAYS),
    ).select_related("account")


def anonymise_deleted_accounts() -> int:
    """Anonymise every deleted account that is due; returns how many."""
    users = list(due_for_anonymisation())
    for user in users:
        anonymise(user)
    return len(users)


def delete_registrations(users: Iterable[User]) -> int:
    """Delete registrations that were never approved, for good.

    Deleting a user for good removes their log (see accounts.auditing).

    Args:
        users: The registrations to delete.

    Returns:
        How many users were deleted.
    """
    users = list(users)
    with transaction.atomic():
        for user in users:
            user.delete()
    return len(users)
