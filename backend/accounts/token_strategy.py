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

Every new refresh token also notes when its login was last used, in
allauth.usersessions' record of the session (last_seen_at), for the list of
logged-in devices. allauth's own tracking (USERSESSIONS_TRACK_ACTIVITY)
would write on every request instead; refreshes come every few minutes
while the app is in use, which is precise enough.
"""

import jwt
from allauth.headless import app_settings
from allauth.headless.tokens.strategies.jwt import JWTTokenStrategy as Base
from allauth.headless.tokens.strategies.jwt.internal import session_key_from_sid
from django.http import HttpRequest
from django.utils import timezone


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
        result = super().refresh_token(refresh_token)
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
