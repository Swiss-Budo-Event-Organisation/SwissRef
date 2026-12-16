from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.http import HttpResponse
from django.urls import reverse
from rest_framework.negotiation import BaseContentNegotiation
from rest_framework.permissions import AllowAny
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import BaseRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from calendars.feed import build
from calendars.models import CalendarFeed
from calendars.models import new_token
from calendars.serializers import CalendarFeedSerializer
from calendars.tasks import build_feed


def _feed_data(request: Request, feed: CalendarFeed) -> dict:
    """Describe a feed for the response.

    Args:
        request: The current request, to build the absolute URL.
        feed: The user's feed.

    Returns:
        Whether the feed is enabled and, if so, the URL to subscribe to.
    """
    url = None
    if feed.enabled:
        url = request.build_absolute_uri(
            reverse("calendar-feed-file", kwargs={"token": feed.token})
        )
    return {"enabled": feed.enabled, "url": url}


class CalendarFeedView(APIView):
    """
    The user's calendar feed: whether it is on and its URL (GET), or turn it
    on or off (PUT, with `enabled`). Turning it on builds it, so the URL
    works right away; turning it off makes the URL return an error until it
    is turned on again.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        """Show the user's feed: whether it is on, and its URL if so.

        Args:
            request: The current request.

        Returns:
            The state of the feed.
        """
        feed, _created = CalendarFeed.objects.get_or_create(user=request.user)
        return Response(_feed_data(request, feed))

    def put(self, request: Request) -> Response:
        """Switch the user's feed on or off.

        Switching it on builds it in the background.

        Args:
            request: The current request, with `enabled`.

        Returns:
            The new state of the feed.
        """
        serializer = CalendarFeedSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        feed, _created = CalendarFeed.objects.get_or_create(user=request.user)
        feed.enabled = serializer.validated_data["enabled"]
        feed.save(update_fields=["enabled"])
        if feed.enabled:
            # Built in the background; calendar apps that fetch it first build
            # it themselves (see CalendarFeedFileView).
            transaction.on_commit(lambda: build_feed.delay(feed.pk))
        return Response(_feed_data(request, feed))


class CalendarFeedResetView(APIView):
    """A new URL for the user's calendar feed; the old one stops working."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        """Replace the token of the user's feed, which invalidates the old URL.

        Args:
            request: The current request.

        Returns:
            The state of the feed with the new URL.
        """
        feed, _created = CalendarFeed.objects.get_or_create(user=request.user)
        feed.token = new_token()
        feed.save(update_fields=["token"])
        return Response(_feed_data(request, feed))


class CalendarFeedThrottle(AnonRateThrottle):
    scope = "calendar_feed"

    def get_rate(self) -> str:
        """Give the throttle rate from CALENDAR_FEED_THROTTLE_RATE."""
        return settings.CALENDAR_FEED_THROTTLE_RATE


class PlainTextRenderer(BaseRenderer):
    """Render errors of the feed file as a bare text line."""

    media_type = "text/plain"
    format = "txt"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None) -> bytes:
        """Give the error message as plain text, nothing else."""
        if isinstance(data, dict):
            data = data.get("detail", "")
        return str(data or "").encode(self.charset)


class IgnoreAcceptNegotiation(BaseContentNegotiation):
    """Always answer in plain text, whatever a calendar app asks for."""

    def select_parser(self, request, parsers):
        """Pick the first parser."""
        return parsers[0] if parsers else None

    def select_renderer(self, request, renderers, format_suffix=None):
        """Pick the first renderer, ignoring the Accept header."""
        renderer = renderers[0]
        return renderer, renderer.media_type


class CalendarFeedFileView(APIView):
    """
    The calendar feed as calendar apps fetch it, by the token in its URL and
    without logging in. Unknown tokens, feeds that are off and the feeds of
    deactivated users return 404.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CalendarFeedThrottle]
    renderer_classes = [PlainTextRenderer]
    content_negotiation_class = IgnoreAcceptNegotiation

    def get(self, request: Request, token: str) -> HttpResponse:
        """Serve the feed of the token as an .ics file.

        A feed that was never built is built first.

        Args:
            request: The current request.
            token: The token from the URL.

        Returns:
            The calendar.

        Raises:
            Http404: If no enabled feed of an active user has the token.
        """
        feed = (
            CalendarFeed.objects.filter(token=token, enabled=True, user__is_active=True)
            .select_related("user")
            .first()
        )
        if feed is None:
            raise Http404
        if feed.built is None:
            build(feed)
        response = HttpResponse(
            feed.content, content_type="text/calendar; charset=utf-8"
        )
        response["Content-Disposition"] = 'inline; filename="swissref.ics"'
        response["Cache-Control"] = "private, max-age=3600"
        return response
