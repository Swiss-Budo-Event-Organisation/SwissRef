"""
Logging out every other session of the user, through allauth's app client.

allauth.usersessions keeps a record of each login's session. Its flow
end_other_sessions deletes the other sessions of the user, and with them
their tokens: they are checked against their session (stateful validation).
That covers the admin's login as well.

The device that asks stays logged in, but not with its old tokens: a copy of
them may be what the user wants to get rid of. So its session gets a new key
first, which revokes the old tokens, and the response carries a fresh pair
for the new key. Its refresh token goes into the cookie
(accounts.refresh_cookie).
"""

from typing import Any

from allauth.headless import app_settings as headless_settings
from allauth.headless.base.views import AuthenticatedAPIView
from allauth.headless.constants import Client
from allauth.headless.internal.restkit.response import APIResponse
from allauth.headless.usersessions.response import SessionsResponse
from allauth.headless.usersessions.views import SessionsView
from allauth.usersessions.internal.flows.sessions import end_other_sessions
from allauth.usersessions.models import UserSession
from rest_framework.request import Request


class EndOtherSessionsView(AuthenticatedAPIView):
    def delete(self, request: Request, *args: Any, **kwargs: Any) -> APIResponse:
        """End the user's other sessions and keep the current one.

        The current session gets a new key and new tokens.

        Args:
            request: The current request.
            *args: Positional arguments of the view.
            **kwargs: Keyword arguments of the view.

        Returns:
            The response with the new tokens in its meta.
        """
        # request.session is the session of the tokens the request came with.
        request.session.cycle_key()
        # The record of the old key no longer counts as current, so it ends
        # with the others.
        end_other_sessions(request, request.user)
        UserSession.objects.create_from_request(request)
        tokens = headless_settings.TOKEN_STRATEGY.create_access_token_payload(request)
        return APIResponse(request, meta=tokens)


end_other_sessions_view = EndOtherSessionsView.as_api_view(client=Client.APP)


class LastUseSessionsResponse(SessionsResponse):
    """allauth's list of sessions, always with when each was last used."""

    def _session_data(self, session: UserSession) -> dict:
        """Describe a session, with when it was last used.

        Args:
            session: The session.

        Returns:
            The data of allauth's session list, and `last_seen_at`.
        """
        data = super()._session_data(session)
        data["last_seen_at"] = session.last_seen_at.timestamp()
        return data


class SessionsWithLastUseView(SessionsView):
    """
    allauth's list of the user's sessions, and ending some of them. Its list
    names when a session was last used only if allauth tracks every request;
    here the refreshes note it (accounts.token_strategy).
    """

    def _respond_session_list(self) -> LastUseSessionsResponse:
        """Respond with the user's sessions, after dropping the expired ones.

        Returns:
            The list of sessions.
        """
        sessions = UserSession.objects.purge_and_list(self.request.user)
        return LastUseSessionsResponse(self.request, sessions)


sessions_view = SessionsWithLastUseView.as_api_view(client=Client.APP)
