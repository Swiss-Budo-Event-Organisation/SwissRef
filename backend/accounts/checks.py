"""
Checks run by `manage.py check --deploy`: settings for login and second
factors that are only acceptable in development and tests.
"""

from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.core.checks import Error
from django.core.checks import Tags
from django.core.checks import Warning
from django.core.checks import register


@register(Tags.security, deploy=True)
def check_authentication_settings(
    app_configs: Iterable | None, **kwargs: Any
) -> list[Error]:
    """Check that the authentication settings are safe for production.

    Args:
        app_configs: The apps to check, not used.
        **kwargs: Other arguments of the check framework.

    Returns:
        The errors: insecure settings for passkeys or second factors, and a
        missing relying party of passkeys.
    """
    errors = []
    if getattr(settings, "MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN", False):
        errors.append(
            Error(
                "MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN accepts passkeys from any "
                "origin, including plain http.",
                hint="Only enable it in the local and test settings.",
                id="accounts.E001",
            )
        )
    if getattr(settings, "MFA_TOTP_INSECURE_BYPASS_CODE", None):
        errors.append(
            Error(
                "MFA_TOTP_INSECURE_BYPASS_CODE lets anyone pass the second factor.",
                id="accounts.E002",
            )
        )
    if not getattr(settings, "MFA_WEBAUTHN_RP_ID", ""):
        errors.append(
            Error(
                "MFA_WEBAUTHN_RP_ID is not set, so passkeys are bound to the "
                "Host header of each request.",
                hint="Set it to the public domain.",
                id="accounts.E003",
            )
        )
    if not getattr(settings, "MFA_ENCRYPTION_KEYS", None):
        errors.append(
            Error(
                "MFA_ENCRYPTION_KEYS is not set, so second factor secrets are "
                "encrypted with a key derived from SECRET_KEY.",
                id="accounts.E004",
            )
        )
    if not getattr(settings, "ALTCHA_HMAC_KEY", ""):
        errors.append(
            Error(
                "ALTCHA_HMAC_KEY is not set, so the bot-check challenges are "
                "signed with a key derived from SECRET_KEY.",
                id="accounts.E006",
            )
        )
    if not getattr(settings, "ALLAUTH_TRUSTED_PROXY_COUNT", 0):
        errors.append(
            Warning(
                "ALLAUTH_TRUSTED_PROXY_COUNT is 0, so behind a proxy every "
                "client gets the proxy's address and all of them share one "
                "limit for failed logins and registrations.",
                hint="Set it to the number of proxies in front of Django.",
                id="accounts.W001",
            )
        )
    if not getattr(settings, "REFRESH_TOKEN_COOKIE_SECURE", False):
        errors.append(
            Error(
                "REFRESH_TOKEN_COOKIE_SECURE is off, so the refresh token "
                "cookie is also sent over plain http.",
                hint="Only turn it off in the local and test settings.",
                id="accounts.E007",
            )
        )
    if getattr(settings, "HEADLESS_JWT_ALGORITHM", "") != "RS256":
        errors.append(
            Error(
                "Login tokens are not signed with RS256.",
                hint="Set JWT_PRIVATE_KEY.",
                id="accounts.E005",
            )
        )
    return errors
