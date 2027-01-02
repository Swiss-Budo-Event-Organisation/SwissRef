"""
The login of Cycle Invoice. Signing in with CYCLE_INVOICE_USERNAME and
CYCLE_INVOICE_PASSWORD gives a short-lived access token and a refresh token
that gets new ones, sent as the cookies `auth-jwt` and `auth-refresh-jwt`.

The tokens are kept encrypted in the cache, so that all processes share them,
and one process at a time gets new ones. A rejected login is not tried again
for a while, as repeating it could lock the account.

The answers give the tokens as `access` and `refresh`, and as these cookies.
The account must not use two-factor authentication: the login then answers
without tokens, which counts as rejected.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.crypto import salted_hmac

from accounts.adapter import mfa_fernet

ACCESS_COOKIE = "auth-jwt"
REFRESH_COOKIE = "auth-refresh-jwt"
LOGIN_PATH = "api/auth/login/"
REFRESH_PATH = "api/auth/token/refresh/"

#: How long tokens are kept, and a rejected login is not repeated.
KEEP_SECONDS = 7 * 24 * 60 * 60
REJECTED_SECONDS = 60 * 60

#: How long the lock is held at most, and waited for.
LOCK_SECONDS = 60
WAIT_SECONDS = 40


def _key(name: str) -> str:
    """The cache key; other credentials in the settings have other keys."""
    credentials = (
        f"{settings.CYCLE_INVOICE_USERNAME}\n{settings.CYCLE_INVOICE_PASSWORD}"
    )
    return (
        f"cycle-invoice:{name}:{salted_hmac('cycle-invoice', credentials).hexdigest()}"
    )


def tokens() -> tuple[str, str]:
    """The stored access and refresh token; either may be empty."""
    stored = cache.get(_key("tokens"))
    if not stored:
        return "", ""
    fernet = mfa_fernet()
    access, refresh = (fernet.decrypt(value.encode()).decode() for value in stored)
    return access, refresh


def _store(access: str, refresh: str) -> None:
    """Keep the tokens for all processes."""
    fernet = mfa_fernet()
    values = [fernet.encrypt(value.encode()).decode() for value in (access, refresh)]
    cache.set(_key("tokens"), values, KEEP_SECONDS)


@contextmanager
def _lock() -> Iterator[None]:
    """Let one process at a time get tokens.

    Raises:
        Unreachable: If another one holds the lock for too long.
    """
    from shop.cycle_invoice import Unreachable

    deadline = time.monotonic() + WAIT_SECONDS
    while not cache.add(_key("lock"), True, LOCK_SECONDS):
        if time.monotonic() > deadline:
            raise Unreachable("Login busy")
        time.sleep(0.2)
    try:
        yield
    finally:
        cache.delete(_key("lock"))


def _post(path: str, **kwargs: object) -> tuple[int, str, str]:
    """Ask for tokens.

    Returns:
        The status and the access and refresh token of the answer.

    Raises:
        Unreachable: If the tool could not be asked.
    """
    from shop.cycle_invoice import TIMEOUT
    from shop.cycle_invoice import Unreachable

    try:
        response = requests.request(
            "POST",
            f"{settings.CYCLE_INVOICE_URL.rstrip('/')}/{path}",
            timeout=TIMEOUT,
            allow_redirects=False,
            **kwargs,
        )
    except requests.RequestException as error:
        raise Unreachable(type(error).__name__) from error
    status = response.status_code
    if status == 429 or status >= 500:
        raise Unreachable(f"HTTP {status}")
    try:
        answer = response.json()
    except ValueError:
        answer = {}
    access = response.cookies.get(ACCESS_COOKIE) or answer.get("access")
    refresh = response.cookies.get(REFRESH_COOKIE) or answer.get("refresh")
    return status, access or "", refresh or ""


def renew(used: str) -> str:
    """Get a new access token: with the refresh token, else by signing in.

    Args:
        used: The access token that no longer works, or nothing.

    Returns:
        The new access token.

    Raises:
        LoginRejected: If the username and password are not accepted.
        Unreachable: If the tool could not be asked.
    """
    from shop.cycle_invoice import LoginRejected

    with _lock():
        access, refresh = tokens()
        # Another process was faster.
        if access and access != used:
            return access
        if refresh:
            cookies = {REFRESH_COOKIE: refresh, ACCESS_COOKIE: access}
            status, access, newer = _post(REFRESH_PATH, cookies=cookies)
            if status == 200 and access:
                _store(access, newer or refresh)
                return access
        if cache.get(_key("rejected")):
            raise LoginRejected("Rejected before")
        credentials = {
            # The tool takes the username in the field `email`, though it is
            # not an e-mail address.
            "email": settings.CYCLE_INVOICE_USERNAME,
            "password": settings.CYCLE_INVOICE_PASSWORD,
        }
        status, access, refresh = _post(LOGIN_PATH, json=credentials)
        if status != 200 or not access:
            cache.set(_key("rejected"), True, REJECTED_SECONDS)
            raise LoginRejected(f"HTTP {status}")
        _store(access, refresh)
        return access
