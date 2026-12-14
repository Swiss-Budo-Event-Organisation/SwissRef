"""
Checks of usernames and e-mail addresses shared by the account forms, and
the name users are shown by.
"""

import re

from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _

# How anonymised accounts are shown, e.g. in earlier invitations.
DELETED_USER = _("Deleted user")
# The usernames of anonymised accounts start with this.
ANONYMISED_PREFIX = "deleted:"


def email_taken(email: str, exclude: User | None = None) -> bool:
    """Tell whether another user has the address.

    Args:
        email: The address, compared without regard to case.
        exclude: A user to disregard.

    Returns:
        True if the address is taken.
    """
    users = User.objects.filter(email__iexact=email)
    if exclude is not None:
        users = users.exclude(pk=exclude.pk)
    return users.exists()


def free_username(email: str) -> str:
    """Make a free username from an e-mail address.

    For nina.newbie@example.com that is "nina.newbie", with a number added
    while it is taken.

    Args:
        email: The e-mail address.

    Returns:
        The username.
    """
    base = re.sub(r"[^\w.@+-]", "", email.split("@", 1)[0])[:140] or "user"
    username, number = base, 1
    while User.objects.filter(username__iexact=username).exists():
        number += 1
        username = f"{base}{number}"
    return username


def anonymised_username(user: User) -> str:
    """Give the username of an anonymised account.

    The colon is not allowed in usernames, so no other account can have it.

    Args:
        user: The anonymised user.

    Returns:
        The username.
    """
    return f"{ANONYMISED_PREFIX}{user.pk}"


def display_name(user: User) -> str:
    """Give the name to show for a user.

    Args:
        user: The user.

    Returns:
        The user's full name, or else their username; "Deleted user" once a
        deleted account is anonymised (see accounts.deletion).
    """
    full = " ".join([user.first_name, user.last_name]).strip()
    if full:
        return full
    if user.username.startswith(ANONYMISED_PREFIX):
        return str(DELETED_USER)
    return user.username
