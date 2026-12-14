"""
Resetting another user's login security, for staff members (see
accounts.permissions.can_reset_security): their second factors, and a
link to set a new password.
"""

from allauth.mfa.models import Authenticator
from django.contrib.auth.models import User


def second_factors(user: User) -> dict:
    """What the user has set up besides the password."""
    types = list(Authenticator.objects.filter(user=user).values_list("type", flat=True))
    return {
        "totp": Authenticator.Type.TOTP in types,
        "recovery_codes": Authenticator.Type.RECOVERY_CODES in types,
        "passkeys": types.count(Authenticator.Type.WEBAUTHN),
    }


def remove_second_factors(user: User) -> int:
    """Remove the user's second factors.

    The authenticator app, the recovery codes and the passkeys go, so the
    user logs in with the password alone.

    Args:
        user: The user whose second factors are removed.

    Returns:
        How many were removed.
    """
    removed, _ = Authenticator.objects.filter(user=user).delete()
    return removed
