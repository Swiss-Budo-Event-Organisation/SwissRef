"""
Catches the unexpected errors of requests: the user gets a generic answer,
and staff members get the error in the error log.

This runs after the request's transaction was rolled back, so the entry is
not lost with it. Errors that Django or DRF turn into answers (404, 403,
validation errors and the like) are not unexpected and are not recorded.
"""

import json
import logging
import traceback
from collections.abc import Callable
from typing import Any

from django.core.exceptions import BadRequest
from django.core.exceptions import PermissionDenied
from django.core.exceptions import SuspiciousOperation
from django.db import transaction
from django.http import Http404
from django.http import HttpRequest
from django.http import HttpResponse
from rest_framework.exceptions import APIException

from api.errors import error_response
from api.errors import is_api
from errorlog.models import ErrorLog
from errorlog.redact import bounded
from errorlog.redact import is_secret
from errorlog.redact import redact

logger = logging.getLogger("errorlog")
# Django logs unexpected errors here; so does this middleware, as it answers instead.
request_logger = logging.getLogger("django.request")

# Bodies are read only up to this size, and only as JSON or a form.
MAX_BODY = 100_000
STACK_LIMIT = 50_000
EXPECTED = (
    Http404,
    PermissionDenied,
    SuspiciousOperation,
    BadRequest,
    APIException,
)


class ErrorLogMiddleware:
    """Remember the payload of API calls and record their unexpected errors."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        """Set up the middleware.

        Args:
            get_response: The next handler.
        """
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Keep the body of a call that may fail, then pass it on.

        Reading the body here, once, lets the view read it as usual and lets
        the error log show it, which the stream no longer could afterwards.

        Args:
            request: The request.

        Returns:
            The response.
        """
        if is_api(request) and request.method not in ("GET", "HEAD", "OPTIONS"):
            try:
                if int(request.META.get("CONTENT_LENGTH") or 0) <= MAX_BODY:
                    request.body  # noqa: B018 (reading it caches it)
            except Exception:
                # The view reports an unreadable body in its own way.
                pass
        return self.get_response(request)

    def process_exception(
        self, request: HttpRequest, exception: Exception
    ) -> HttpResponse | None:
        """Record an unexpected error and answer the API generically.

        Args:
            request: The request.
            exception: What the view raised.

        Returns:
            A generic 500 answer for the API; None for other paths and for
            expected errors, which Django answers as usual.
        """
        if isinstance(exception, EXPECTED):
            return None
        request_logger.error(
            "Internal Server Error: %s",
            request.path,
            exc_info=exception,
            extra={"status_code": 500, "request": request},
        )
        try:
            with transaction.atomic():
                record(request, exception)
        except Exception:
            # Failing to record must never change what the user gets.
            logger.exception("The error could not be recorded.")
        if is_api(request):
            return error_response(500, "Server error.")
        return None


def record(request: HttpRequest, exception: BaseException) -> ErrorLog:
    """Write an error of a request into the error log.

    Args:
        request: The request.
        exception: The error.

    Returns:
        The new entry.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        user = None
    return ErrorLog.objects.create(
        method=request.method or "",
        endpoint=_endpoint(request)[:2000],
        payload=bounded(_payload(request)) or None,
        error_type=type(exception).__qualname__[:255],
        message=str(exception)[:STACK_LIMIT],
        error_stack="".join(traceback.format_exception(exception))[-STACK_LIMIT:],
        user=user,
        user_repr=str(user)[:255] if user else "",
    )


def _endpoint(request: HttpRequest) -> str:
    """Give the path, with secrets in it (such as a feed's token) masked."""
    path = request.path
    match = getattr(request, "resolver_match", None)
    for name, value in (match.kwargs if match else {}).items():
        if is_secret(name) and value:
            path = path.replace(str(value), f"<{name}>")
    return path


def _payload(request: HttpRequest) -> dict[str, Any] | None:
    """Give the query and the body of the call, without secrets."""
    payload: dict[str, Any] = {}
    if request.GET:
        payload["query"] = redact(
            {k: v if len(v) > 1 else v[0] for k, v in request.GET.lists()}
        )
    body = getattr(request, "_body", None)
    if body:
        kind = (request.content_type or "").lower()
        if kind == "application/json":
            try:
                payload["body"] = redact(json.loads(body))
            except ValueError:
                payload["body"] = "[not valid JSON]"
        elif kind == "application/x-www-form-urlencoded":
            payload["body"] = redact(
                {k: v if len(v) > 1 else v[0] for k, v in request.POST.lists()}
            )
        else:
            payload["body"] = f"[{kind or 'unknown type'}, not shown]"
    elif request.method not in ("GET", "HEAD", "OPTIONS") and int(
        request.META.get("CONTENT_LENGTH") or 0
    ):
        payload["body"] = "[too large, not shown]"
    return payload or None
