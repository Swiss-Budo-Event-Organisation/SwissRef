from django.conf import settings
from django.http import Http404
from django.http import HttpResponse
from django.urls import reverse
from rest_framework.permissions import AllowAny
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from calendars.feed import build
from calendars.models import CalendarFeed
from calendars.models import new_token
from calendars.serializers import CalendarFeedSerializer


def _feed_data(request, feed: CalendarFeed) -> dict:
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

    def get(self, request):
        feed, _created = CalendarFeed.objects.get_or_create(user=request.user)
        return Response(_feed_data(request, feed))

    def put(self, request):
        serializer = CalendarFeedSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        feed, _created = CalendarFeed.objects.get_or_create(user=request.user)
        feed.enabled = serializer.validated_data["enabled"]
        feed.save(update_fields=["enabled"])
        if feed.enabled:
            build(feed)
        return Response(_feed_data(request, feed))


class CalendarFeedResetView(APIView):
    """A new URL for the user's calendar feed; the old one stops working."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        feed, _created = CalendarFeed.objects.get_or_create(user=request.user)
        feed.token = new_token()
        feed.save(update_fields=["token"])
        return Response(_feed_data(request, feed))


class CalendarFeedThrottle(AnonRateThrottle):
    scope = "calendar_feed"

    def get_rate(self):
        return settings.CALENDAR_FEED_THROTTLE_RATE


class CalendarFeedFileView(APIView):
    """
    The calendar feed as calendar apps fetch it, by the token in its URL and
    without logging in. Unknown tokens, feeds that are off and the feeds of
    deactivated users return 404.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CalendarFeedThrottle]

    def get(self, request, token):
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
