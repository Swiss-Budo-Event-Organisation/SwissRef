"""
Changing the password through allauth's app client without losing the login
on the device that changed it.

Django rotates the session key when the password changes, which logs out
every other device: their tokens name a session whose password hash no
longer matches. It also invalidates the tokens of the current device, since
they name the old session key, and allauth's response only carries a new
session token. So the response gets a fresh pair of JWTs for the rotated
session as well.
"""

from __future__ import annotations

import json
from functools import wraps
from typing import TYPE_CHECKING
from typing import Any

from allauth.account.signals import password_changed
from allauth.headless import app_settings as headless_settings
from allauth.headless.account.views import ChangePasswordView
from allauth.headless.constants import Client
from django.db.models import Model
from django.dispatch import receiver
from django.http import HttpRequest
from django.http import HttpResponse

if TYPE_CHECKING:
    from django.contrib.auth.models import User

TOKENS_ATTRIBUTE = "_tokens_after_password_change"

allauth_change_password = ChangePasswordView.as_api_view(client=Client.APP)


@receiver(password_changed)
def issue_tokens_for_rotated_session(
    sender: type[Model], request: HttpRequest, user: User, **kwargs: Any
) -> None:
    """Issue the tokens for the rotated session after a password change.

    Runs inside allauth's view, while request.session is the user's rotated
    session.

    Args:
        sender: The signal's sender.
        request: The current request.
        user: The user who changed their password.
        **kwargs: Other arguments of the signal.
    """
    headless = getattr(getattr(request, "allauth", None), "headless", None)
    if headless is None or headless.client != Client.APP:
        return
    tokens = headless_settings.TOKEN_STRATEGY.create_access_token_payload(request)
    setattr(request, TOKENS_ATTRIBUTE, tokens)


# Takes over the markers of allauth's view: exempt from CSRF checks (the app
# client authenticates with tokens, not cookies) and open to anonymous
# requests, which allauth then answers itself.
@wraps(allauth_change_password)
def change_password(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
    """allauth's password change, with the new tokens in the response's meta."""
    response = allauth_change_password(request, *args, **kwargs)
    tokens = getattr(request, TOKENS_ATTRIBUTE, None)
    if tokens and response.status_code == 200:
        body = json.loads(response.content)
        body.setdefault("meta", {}).update(tokens)
        response.content = json.dumps(body)
    return response
