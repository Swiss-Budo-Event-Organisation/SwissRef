"""Plain, minimal error responses for the API.

Whatever goes wrong under /api/ or /_allauth/, the client gets a short JSON
body with a generic message, never an HTML page, a traceback or the text of
an exception. Elsewhere (the admin) Django's own pages stay.
"""

from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from django.http import HttpRequest
from django.http import HttpResponse
from django.http import JsonResponse
from django.views.csrf import csrf_failure as django_csrf_failure
from django.views.defaults import bad_request as django_bad_request
from django.views.defaults import page_not_found as django_page_not_found
from django.views.defaults import permission_denied as django_permission_denied
from django.views.defaults import server_error as django_server_error
from rest_framework import exceptions
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.response import Response

API_PREFIXES = ("/api/", "/_allauth/")


class UserFacingError(ValueError):
    """An error whose message is written for the user and may be shown to them.

    This is the only kind of exception whose text reaches a user. Raise it
    with a short, translated sentence that helps them (what was refused and
    why), and turn it into an answer with `.message`, never `str()` of an
    arbitrary exception. Everything else is unexpected: the user gets the
    generic "Server error." and the details go to the error log (errorlog).
    """

    @property
    def message(self) -> str:
        """Give the sentence for the user."""
        return str(self.args[0]) if self.args else ""


def is_api(request: HttpRequest) -> bool:
    """Tell whether a request is for the API."""
    return request.path.startswith(API_PREFIXES)


def error_response(status: int, detail: str) -> JsonResponse:
    """Build the JSON response of an error.

    Args:
        status: The HTTP status.
        detail: The generic message.

    Returns:
        The response.
    """
    return JsonResponse({"detail": detail}, status=status)


class JsonOnlyNegotiation(DefaultContentNegotiation):
    """Answer in JSON whatever the Accept header asks for.

    Otherwise a browser, which asks for text/html, would get a 406 that
    differs from the other responses.
    """

    def select_renderer(self, request, renderers, format_suffix=None):
        """Give the first renderer, JSON, with its media type."""
        renderer = renderers[0]
        return renderer, renderer.media_type


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Handle the exceptions of API views.

    The messages of Django's Http404 and PermissionDenied name models and
    lookups ("No Event matches the given query."), so they are replaced by
    the generic ones of DRF, and so is the parser's message. The messages of
    DRF's own exceptions are written for the user and stay.

    Args:
        exc: The exception.
        context: The view and request.

    Returns:
        The response, or None for an exception DRF does not handle, which
        then ends in the 500 handler.
    """
    # Imported here: DRF's views read the settings, which name this module.
    from rest_framework.views import exception_handler as drf_exception_handler

    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()
    elif isinstance(exc, exceptions.ParseError):
        # The parser's message quotes the position and the text it choked on.
        exc = exceptions.ParseError("Malformed request.")
    return drf_exception_handler(exc, context)


def bad_request(request: HttpRequest, exception: Exception) -> HttpResponse:
    """Answer a malformed request (400)."""
    if is_api(request):
        return error_response(400, "Bad request.")
    return django_bad_request(request, exception)


def permission_denied(request: HttpRequest, exception: Exception) -> HttpResponse:
    """Answer a forbidden request (403)."""
    if is_api(request):
        return error_response(403, "Forbidden.")
    return django_permission_denied(request, exception)


def not_found(request: HttpRequest, exception: Exception) -> HttpResponse:
    """Answer a request for an unknown address (404)."""
    if is_api(request):
        return error_response(404, "Not found.")
    return django_page_not_found(request, exception)


def server_error(request: HttpRequest) -> HttpResponse:
    """Answer a request that failed in the server (500)."""
    if is_api(request):
        return error_response(500, "Server error.")
    return django_server_error(request)


def csrf_failure(request: HttpRequest, reason: str = "") -> HttpResponse:
    """Answer a request that failed the CSRF check (403), without the reason."""
    if is_api(request):
        return error_response(403, "Forbidden.")
    return django_csrf_failure(request, reason=reason)
