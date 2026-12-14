"""
Protection of the public forms (registration and login) against bots,
without anything for people to solve.

- A form token: the form fetches a signed timestamp when it opens. A form
  sent without one, after FORM_GUARD_MAX_AGE, or sooner than
  FORM_GUARD_MIN_SECONDS after it opened was not filled in by a person.
- A honeypot: a field named "website" that people never see, so it stays
  empty. Bots that fill in every field fill it in too.
- ALTCHA: a proof of work the browser solves in the background
  (https://altcha.org). The challenges are signed with ALTCHA_HMAC_KEY and
  each solution is accepted only once. Registration always needs one, the
  login only after LOGIN_CHALLENGE_AFTER failed attempts from the same
  address or for the same username.
"""

import datetime
import hashlib
import time
from collections.abc import Mapping
from enum import StrEnum
from typing import Any

import altcha
from allauth.account.adapter import get_adapter
from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.http import HttpRequest

FORM_SALT = "accounts.form-guard"
HONEYPOT_FIELD = "website"
CHALLENGE_SECONDS = 10 * 60
FAILURE_SECONDS = 15 * 60


class Purpose(StrEnum):
    REGISTER = "register"
    LOGIN = "login"


class FormProblem(StrEnum):
    HONEYPOT = "honeypot"
    MISSING = "missing"
    EXPIRED = "expired"
    TOO_FAST = "too_fast"


def make_form_token(purpose: str, issued: float | None = None) -> str:
    """A token for a form that opens now (or at issued, for tests)."""
    issued = time.time() if issued is None else issued
    return signing.dumps({"p": str(purpose), "t": issued}, salt=FORM_SALT)


def check_form(data: Mapping[str, Any], purpose: str) -> FormProblem | None:
    """What gives the sent form away as a bot's, or None."""
    if str(data.get(HONEYPOT_FIELD) or "").strip():
        return FormProblem.HONEYPOT
    token = data.get("form_token")
    if not token or not isinstance(token, str):
        return FormProblem.MISSING
    try:
        payload = signing.loads(token, salt=FORM_SALT)
    except signing.BadSignature:
        return FormProblem.MISSING
    issued = payload.get("t")
    if payload.get("p") != str(purpose) or not isinstance(issued, (int, float)):
        return FormProblem.MISSING
    age = time.time() - issued
    if age > settings.FORM_GUARD_MAX_AGE:
        return FormProblem.EXPIRED
    if age < settings.FORM_GUARD_MIN_SECONDS:
        return FormProblem.TOO_FAST
    return None


# ALTCHA -----------------------------------------------------------------------


def _hmac_key() -> str:
    """Give the key that signs the challenges."""
    return settings.ALTCHA_HMAC_KEY or f"altcha:{settings.SECRET_KEY}"


def new_challenge() -> dict:
    """A signed challenge for the widget, valid for ten minutes."""
    expires = datetime.datetime.now(datetime.UTC) + datetime.timedelta(
        seconds=CHALLENGE_SECONDS
    )
    challenge = altcha.create_challenge(
        algorithm="PBKDF2/SHA-256",
        cost=settings.ALTCHA_COST,
        expires_at=expires,
        hmac_secret=_hmac_key(),
    )
    return challenge.to_dict()


def _used_key(payload: str) -> str | None:
    """The cache key that marks the payload's challenge as used."""
    try:
        signature = altcha.Payload.from_base64(payload).challenge.signature
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    if not signature:
        return None
    return "altcha-used:" + hashlib.sha256(str(signature).encode()).hexdigest()


def verify_challenge(payload: str | None, consume: bool = True) -> bool:
    """Check whether the payload solves one of our challenges.

    Without consume, use_challenge has to follow once the form is accepted,
    so that a form sent back for corrections can be sent again with the same
    solution.

    Args:
        payload: The challenge and its solution, as sent with the form.
        consume: Whether the challenge counts as used after this check.

    Returns:
        True if the challenge is one of ours and was not used yet.
    """
    if not payload or not isinstance(payload, str) or len(payload) > 4096:
        return False
    key = _used_key(payload)
    if key is None:
        return False
    try:
        result = altcha.verify_solution(payload, _hmac_key())
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
    if not result.verified:
        return False
    if not consume:
        return cache.get(key) is None
    return use_challenge(payload)


def use_challenge(payload: str) -> bool:
    """Mark the payload's challenge as used until it expires anyway.

    Args:
        payload: The challenge and its solution, as sent with the form.

    Returns:
        False if it was used already (a replay), True otherwise.
    """
    key = _used_key(payload)
    return key is not None and cache.add(key, True, CHALLENGE_SECONDS + 60)


# Failed logins ----------------------------------------------------------------


def _failure_keys(request: HttpRequest, username: str) -> list[str]:
    """Give the cache keys that count the failed logins.

    Args:
        request: The login request, for the client's IP address.
        username: The address that tried to log in.

    Returns:
        One key for the IP address, and one for the username if given.
    """
    ip = get_adapter().get_client_ip(request)
    keys = [f"login-failures:ip:{ip}"]
    if username:
        name = hashlib.sha256(username.strip().lower().encode()).hexdigest()
        keys.append(f"login-failures:user:{name}")
    return keys


def record_login_failure(request: HttpRequest, username: str) -> None:
    """Count a failed login for the client and for the username.

    Args:
        request: The login request.
        username: The address that tried to log in.
    """
    for key in _failure_keys(request, username):
        cache.add(key, 0, FAILURE_SECONDS)
        try:
            cache.incr(key)
        except ValueError:
            # Expired between add and incr.
            cache.set(key, 1, FAILURE_SECONDS)


def clear_username_failures(request: HttpRequest, username: str) -> None:
    """Forget the failed logins of the client after a successful login.

    The count for the address stays, so an attacker cannot reset it by
    logging in to an account of their own.

    Args:
        request: The login request.
        username: The address that logged in.
    """
    keys = _failure_keys(request, username)
    if len(keys) > 1:
        cache.delete(keys[1])


def login_needs_challenge(request: HttpRequest, username: str) -> bool:
    """Tell whether the login needs a solved challenge.

    Args:
        request: The login request.
        username: The address that tries to log in.

    Returns:
        True once the failures of the client or the username reach
        LOGIN_CHALLENGE_AFTER.
    """
    counts = cache.get_many(_failure_keys(request, username)).values()
    return any(count >= settings.LOGIN_CHALLENGE_AFTER for count in counts)
