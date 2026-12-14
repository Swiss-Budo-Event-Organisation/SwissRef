"""
Users replace their own confirmed e-mail address only with a confirmed one.
The new address waits on the account until the user opens the link sent to
it; until then the e-mails keep going to the current one. Unconfirmed after
the link expired, the new address is forgotten
(accounts.tasks.delete_expired_email_changes).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from accounts import emails
from accounts.users import email_taken

if TYPE_CHECKING:
    from accounts.models import Account


def _forget(account: Account) -> None:
    """Forget the new address waiting for confirmation.

    Args:
        account: The account that asked for the change.
    """
    account.pending_email = ""
    account.pending_email_sent = None
    account.save(update_fields=["pending_email", "pending_email_sent"])


def request_change(user: User, email: str) -> bool:
    """Start the change of the user's own address.

    A confirmed address stays until the new one is confirmed, and a link is
    sent to the new one.

    Args:
        user: The user changing their address.
        email: The new address.

    Returns:
        True if a confirmation link was sent. False if the address is replaced
        right away by the caller.
    """
    account = user.account
    if email.lower() == user.email.lower() or not account.email_confirmed:
        if account.pending_email:
            _forget(account)
        return False
    account.pending_email = email
    account.pending_email_sent = timezone.now()
    account.save(update_fields=["pending_email", "pending_email_sent"])
    emails.confirm_email_change(user)
    return True


@transaction.atomic
def confirm_change(user: User) -> bool:
    """Replace the address by the confirmed new one.

    Args:
        user: The user whose new address was confirmed.

    Returns:
        False if another user took the new address meanwhile; it is
        forgotten then. True otherwise.
    """
    account = user.account
    email = account.pending_email
    if email_taken(email, exclude=user):
        _forget(account)
        return False
    user.email = email
    user.save(update_fields=["email"])
    account.confirmed_email = email
    account.pending_email = ""
    account.pending_email_sent = None
    account.save(
        update_fields=["confirmed_email", "pending_email", "pending_email_sent"]
    )
    return True
