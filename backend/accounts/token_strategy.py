"""
allauth's JWT token strategy, with the login's server-side session kept as
long as its refresh token.

The tokens are checked against the session (stateful validation), so a
refresh token only works while its session exists. Django ends sessions
after SESSION_COOKIE_AGE (24 hours), which would cut a login short of the
refresh token's lifetime. So the session of an app login gets the refresh
token's lifetime instead. It is counted from each save of the session, and
every refresh saves it, as the refresh token is rotated.

The admin's sessions keep SESSION_COOKIE_AGE.

A refresh token is used once. When one that was used already comes back, two
parties hold it: the login's owner and whoever copied it. The login is then
ended, with all its tokens, and the owner logs in again. A token that was
rotated a few seconds ago is the exception (REUSE_GRACE_SECONDS): a client that
did not get the answer of its refresh sends the same token once more.

Every new refresh token also notes when its login was last used, in
allauth.usersessions' record of the session (last_seen_at), for the list of
logged-in devices. allauth's own tracking (USERSESSIONS_TRACK_ACTIVITY)
would write on every request instead; refreshes come every few minutes
while the app is in use, which is precise enough.
"""

import logging

import jwt
from allauth.headless import app_settings
from allauth.headless.tokens.strategies.jwt import JWTTokenStrategy as Base
from allauth.headless.tokens.strategies.jwt import internal
from allauth.headless.tokens.strategies.jwt.internal import session_key_from_sid
from django.core.cache import cache
from django.http import HttpRequest
from django.utils import timezone

logger = logging.getLogger(__name__)

#: How long after a refresh the old token is a failed retry, not a theft.
REUSE_GRACE_SECONDS = 15


class JWTTokenStrategy(Base):
    def create_access_token_payload(self, request: HttpRequest) -> dict | None:
        """Create the tokens, and let the session last as long as the refresh token.

        Args:
            request: The current request.

        Returns:
            The tokens, None if there is none.
        """
        payload = super().create_access_token_payload(request)
        if payload is not None:
            request.session.set_expiry(app_settings.JWT_REFRESH_TOKEN_EXPIRES_IN)
        return payload

    def refresh_token(self, refresh_token: str) -> tuple[str, str] | None:
        """Refresh the tokens and note when the session was last used.

        Args:
            refresh_token: The refresh token.

        Returns:
            The new tokens, None if the refresh token is not valid.
        """
        # The signature and expiry are checked; None for anything else.
        payload = internal.decode_token(refresh_token, "refresh")
        result = super().refresh_token(refresh_token)
        if payload is not None:
            if result is None:
                end_login_of_reused_token(payload)
            else:
                cache.set(_rotated_key(payload), True, REUSE_GRACE_SECONDS)
        if result is not None:
            _, next_refresh_token = result
            # Signed by allauth just now.
            sid = jwt.decode(next_refresh_token, options={"verify_signature": False})
            session_key = session_key_from_sid(sid.get("sid", ""))
            if session_key:
                from allauth.usersessions.models import UserSession

                UserSession.objects.filter(session_key=session_key).update(
                    last_seen_at=timezone.now()
                )
        return result


def _rotated_key(payload: dict) -> str:
    """The cache key that notes a refresh token was rotated just now."""
    return f"refresh-token-rotated:{payload['jti']}"


def end_login_of_reused_token(payload: dict) -> None:
    """End the login a refresh token belongs to, if it was used before.

    Args:
        payload: The claims of a refresh token with a valid signature that
            was refused.
    """
    session = internal.get_token_session(payload)
    if session is None:
        return
    if payload["jti"] in internal.get_refresh_token_state(session):
        # Still valid: refused for another reason, e.g. the user is inactive.
        return
    if cache.get(_rotated_key(payload)):
        return
    from allauth.usersessions.models import UserSession

    logger.warning(
        "A used refresh token of user %s came back: login %s ended.",
        payload["sub"],
        (session.session_key or "")[-6:],
    )
    UserSession.objects.filter(session_key=session.session_key).delete()
    session.delete()
