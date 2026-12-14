"""
allauth's login with username and password, guarded against bots (see
accounts.guard): it needs a form token and an empty honeypot, and after
LOGIN_CHALLENGE_AFTER failed attempts from the same address or for the same
username also a solved challenge.

Every login with a password goes through check_attempt and record_result:
the app's login here and the admin's login (accounts.forms.AdminLoginForm).
Both are allauth's login flows, so allauth's rate limits and second factors
apply to both as well.

When a challenge is needed, the app's answer says so in
meta.challenge_required, so the login form shows the widget before the next
attempt. Passkey logins, second factors and reauthentication are other
endpoints and stay as they are.
"""

import json
from dataclasses import dataclass
from functools import wraps
from typing import Any

from allauth.headless.account.views import LoginView
from allauth.headless.constants import Client
from django.http import HttpRequest
from django.http import HttpResponse
from django.http import JsonResponse
from django.utils.translation import gettext_lazy as _

from accounts import guard
from accounts.guard import FormProblem
from accounts.guard import Purpose

allauth_login = LoginView.as_api_view(client=Client.APP)

WRONG_LOGIN = _("The username and/or password you specified are not correct.")
FORM_EXPIRED = _("This form has expired. Reload the page and try again.")
CHALLENGE_REQUIRED = _(
    "Too many failed attempts. Wait for the automatic check to finish, then "
    "log in again."
)


@dataclass(frozen=True)
class Refusal:
    """Why a login attempt is turned down before its password is checked."""

    code: str
    message: str
    challenge_required: bool = False


def check_attempt(
    request: HttpRequest, data: dict[str, Any], username: str
) -> Refusal | None:
    """Check whether the sent login form may be checked at all.

    It needs a valid form token and an empty honeypot, and after too many
    failures a solved challenge.

    Args:
        request: The login request.
        data: The sent form data.
        username: The address that tries to log in.

    Returns:
        None if the form may be checked, else the reason for the refusal.
    """
    problem = guard.check_form(data, Purpose.LOGIN)
    if problem in (FormProblem.MISSING, FormProblem.EXPIRED):
        return Refusal("form_expired", FORM_EXPIRED)
    if problem is not None:
        # A filled honeypot or a form sent too fast: answered like a wrong
        # password, and counted as a failure.
        guard.record_login_failure(request, username)
        return Refusal(
            "invalid_login",
            WRONG_LOGIN,
            guard.login_needs_challenge(request, username),
        )
    if guard.login_needs_challenge(request, username) and not guard.verify_challenge(
        data.get("altcha")
    ):
        return Refusal("challenge_required", CHALLENGE_REQUIRED, True)
    return None


def record_result(request: HttpRequest, username: str, password_correct: bool) -> None:
    """Count a failed attempt, or forget the username's failures."""
    if password_correct:
        guard.clear_username_failures(request, username)
    else:
        guard.record_login_failure(request, username)


def error(code: str, message: str, challenge_required: bool = False) -> JsonResponse:
    """Build the error response of a refused login in allauth's format.

    Args:
        code: The code the frontend reacts to.
        message: The message for the user.
        challenge_required: Whether to tell the frontend to show a challenge.

    Returns:
        The response with status 400.
    """
    body = {"status": 400, "errors": [{"code": code, "message": message}]}
    if challenge_required:
        body["meta"] = {"challenge_required": True}
    return JsonResponse(body, status=400)


def _body(request: HttpRequest) -> dict:
    """Read the JSON body of the request.

    Args:
        request: The request.

    Returns:
        The body, empty if it is not a JSON object.
    """
    try:
        data = json.loads(request.body or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


@wraps(allauth_login)
def login(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
    """Log in with allauth, guarded against bots and guessing.

    Only POST requests are guarded: the attempt is checked first, and the
    failures are counted. After too many the response tells the frontend to
    show a challenge.

    Args:
        request: The request.
        *args: Positional arguments of allauth's view.
        **kwargs: Keyword arguments of allauth's view.

    Returns:
        The response.
    """
    if request.method != "POST":
        return allauth_login(request, *args, **kwargs)
    data = _body(request)
    username = data.get("username")
    username = username if isinstance(username, str) else ""

    refusal = check_attempt(request, data, username)
    if refusal is not None:
        return error(refusal.code, refusal.message, refusal.challenge_required)

    response = allauth_login(request, *args, **kwargs)
    if response.status_code == 400:
        record_result(request, username, password_correct=False)
        if guard.login_needs_challenge(request, username):
            body = json.loads(response.content)
            body.setdefault("meta", {})["challenge_required"] = True
            response.content = json.dumps(body)
    elif response.status_code in (200, 401):
        # Logged in, or on to the second factor: the password was right.
        record_result(request, username, password_correct=True)
    return response
