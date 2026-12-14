"""
Signed links that confirm a user's e-mail address (of an active user, or of
a new registration), and the links that let an invited user set their
first password.

The token holds the user and the address it was sent to, so it no longer
works once the address changes. A password link also holds a fingerprint
of the current password hash and of when it was sent, so it works only
once and only until a newer link is sent.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core import signing
from django.utils import timezone
from django.utils.crypto import salted_hmac

SALT = "accounts.confirm-email"
# How long a link to confirm an address works.
CONFIRMATION_MAX_AGE = timedelta(hours=1)
# How long a link to set a password works; settings.PASSWORD_RESET_TIMEOUT
# is the same for the links of users who forgot theirs.
PASSWORD_MAX_AGE = timedelta(hours=24)


def make_token(user: User) -> str:
    """Make the token that confirms the user's current address.

    Args:
        user: The user.

    Returns:
        The signed token.
    """
    return signing.dumps({"user": user.pk, "email": user.email.lower()}, salt=SALT)


def confirmation_url(user: User) -> str:
    """Give the link that confirms the user's address.

    Args:
        user: The user.

    Returns:
        The URL of the frontend.
    """
    return f"{settings.FRONTEND_URL}/confirm-email?token={make_token(user)}"


def check_token(token: str) -> User | None:
    """The active user the token confirms the current address of, else None."""
    try:
        data = signing.loads(token, salt=SALT, max_age=CONFIRMATION_MAX_AGE)
    except signing.BadSignature:
        return None
    user = User.objects.filter(pk=data.get("user"), is_active=True).first()
    if user is None or user.email.lower() != data.get("email"):
        return None
    return user


CHANGE_SALT = "accounts.change-email"


def email_change_url(user: User) -> str:
    """The link that confirms the new address the user is changing to."""
    token = signing.dumps(
        {"user": user.pk, "email": user.account.pending_email.lower()},
        salt=CHANGE_SALT,
    )
    return f"{settings.FRONTEND_URL}/confirm-email?token={token}"


def check_email_change_token(token: str) -> User | None:
    """The active user whose new address the token confirms, else None."""
    try:
        data = signing.loads(token, salt=CHANGE_SALT, max_age=CONFIRMATION_MAX_AGE)
    except signing.BadSignature:
        return None
    user = (
        User.objects.filter(pk=data.get("user"), is_active=True)
        .select_related("account")
        .first()
    )
    if user is None or user.account.pending_email.lower() != data.get("email"):
        return None
    return user


REGISTRATION_SALT = "accounts.confirm-registration"


def registration_confirmation_url(user: User) -> str:
    """The link that confirms the address of a new registration."""
    token = signing.dumps(
        {"user": user.pk, "email": user.email.lower()}, salt=REGISTRATION_SALT
    )
    return f"{settings.FRONTEND_URL}/confirm-email?token={token}"


def check_registration_token(token: str) -> User | None:
    """The registration, not approved yet, whose address the token confirms."""
    from accounts.models import UNCONFIRMED_HOURS
    from accounts.models import registrations

    try:
        data = signing.loads(
            token, salt=REGISTRATION_SALT, max_age=timedelta(hours=UNCONFIRMED_HOURS)
        )
    except signing.BadSignature:
        return None
    user = registrations().filter(pk=data.get("user")).first()
    if user is None or user.email.lower() != data.get("email"):
        return None
    return user


PASSWORD_SALT = "accounts.set-password"


def _password_fingerprint(user: User) -> str:
    """Fingerprint the state a password link is valid for.

    It changes when the password is set or a newer link is sent.

    Args:
        user: The user.

    Returns:
        A short hash.
    """
    sent = user.account.password_link_sent
    value = f"{user.password}|{sent.isoformat() if sent else ''}"
    return salted_hmac(PASSWORD_SALT, value).hexdigest()[:20]


def make_password_token(user: User) -> str:
    """A new link to set a password; every older one stops working."""
    account = user.account
    account.password_link_sent = timezone.now()
    account.save(update_fields=["password_link_sent"])
    return signing.dumps(
        {
            "user": user.pk,
            "email": user.email.lower(),
            "password": _password_fingerprint(user),
        },
        salt=PASSWORD_SALT,
    )


def set_password_url(user: User) -> str:
    """Give the link to set a password, and invalidate the older ones.

    Args:
        user: The user.

    Returns:
        The URL of the frontend.
    """
    return f"{settings.FRONTEND_URL}/set-password?token={make_password_token(user)}"


def check_password_token(token: str) -> User | None:
    """Find the user a password token lets set a password.

    Args:
        token: The token from the link.

    Returns:
        The active user, else None: the link is invalid, expired, for another
        address, the password was set since or a newer link was sent.
    """
    try:
        data = signing.loads(token, salt=PASSWORD_SALT, max_age=PASSWORD_MAX_AGE)
    except signing.BadSignature:
        return None
    user = (
        User.objects.filter(pk=data.get("user"), is_active=True)
        .select_related("account")
        .first()
    )
    if user is None or user.email.lower() != data.get("email"):
        return None
    if data.get("password") != _password_fingerprint(user):
        return None
    return user
