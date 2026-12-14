"""
The calendar feed of a user (see calendars.models.CalendarFeed): one entry
for each competition they applied to that starts in the future or started
up to PAST_DAYS ago. How busy it makes them follows the application:

- invited, participated or no show: busy
- selected, before the invitation is sent: tentative
- applied or not selected: free
- cancelled or declined: not in the feed, and neither are deleted events

Building a feed reads the database, so it is done ahead: nightly for the
feeds whose entries changed (rebuild_changed), and REBUILD_DELAY after an
invitation is sent for the referees whose applications it changed
(schedule_rebuild). The URL serves the file built last.
"""

from collections.abc import Iterable
from datetime import datetime
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.db.models import QuerySet
from django.utils import timezone
from django.utils import translation
from django.utils.translation import gettext as _
from icalendar import Calendar
from icalendar import Event as CalendarEvent

from accounts.models import user_language
from calendars.models import CalendarFeed
from competition.invitations import current_invitation
from competition.models import Application
from competition.models import Event
from competition.models import InvitedReferee

# Events stay in the feed this long after they started.
PAST_DAYS = 14
# How long after an invitation is sent the feeds are rebuilt.
REBUILD_DELAY = timedelta(minutes=30)
# How often calendar apps should fetch the feed, at most.
REFRESH_INTERVAL = timedelta(hours=1)

Status = Application.Status

BUSY = "busy"
TENTATIVE = "tentative"
FREE = "free"

AVAILABILITY = {
    Status.INVITED: BUSY,
    Status.PARTICIPATED: BUSY,
    Status.NOSHOW: BUSY,
    Status.SELECTED: TENTATIVE,
    Status.APPLIED: FREE,
    Status.NOTSELECTED: FREE,
}
HIDDEN = [Status.CANCELLED, Status.DECLINED]
# Calendar apps read STATUS and TRANSP; Outlook reads its own property.
PROPERTIES = {
    BUSY: ("CONFIRMED", "OPAQUE", "BUSY"),
    TENTATIVE: ("TENTATIVE", "OPAQUE", "TENTATIVE"),
    FREE: ("TENTATIVE", "TRANSPARENT", "FREE"),
}
# The invited ones have the role and the text of their invitation.
INVITED = [Status.INVITED, Status.PARTICIPATED, Status.NOSHOW]


def window_start(now: datetime | None = None) -> datetime:
    """Competitions that started before this are left out."""
    return (now or timezone.now()) - timedelta(days=PAST_DAYS)


def entries(user: User, now: datetime | None = None) -> QuerySet[Application]:
    """The applications of the user that are in their feed."""
    return (
        Application.objects.filter(
            user__user=user, competition__start__gte=window_start(now)
        )
        .exclude(status__in=HIDDEN)
        .exclude(competition__event__status=Event.Status.DELETED)
        .select_related("competition__event__location__address")
        .order_by("competition__start", "pk")
    )


def _domain() -> str:
    """Give the domain the UIDs of the entries belong to."""
    return urlsplit(settings.FRONTEND_URL).hostname or "localhost"


def _description(application: Application) -> str:
    """Describe an application for the entry of the feed.

    The description has the status, the role of an invited referee, the
    competition's info and the invitation's message.

    Args:
        application: The application of the entry.

    Returns:
        The text of the description.
    """
    competition = application.competition
    lines = [f"{_('Status')}: {application.get_status_display()}"]
    invitation = (
        current_invitation(application) if application.status in INVITED else None
    )
    if invitation is not None:
        row = invitation.invited_referees.filter(application=application).first()
        if row is not None:
            role = InvitedReferee.Role(row.role).label
            lines.append(f"{_('Role')}: {role}")
    if competition.info:
        lines += ["", competition.info]
    if invitation is not None and invitation.message:
        lines += ["", invitation.message]
    lines += ["", f"{settings.FRONTEND_URL}/events/{competition.event_id}"]
    return "\n".join(lines)


def _location(application: Application) -> str:
    """Give the location of the application's event, as name and address.

    Args:
        application: The application of the entry.

    Returns:
        The location as one line.
    """
    location = application.competition.event.location
    return f"{location.name}, {location.address}"


def _entry(application: Application, stamp: datetime) -> CalendarEvent:
    """Make the calendar entry of an application.

    Args:
        application: The application to show.
        stamp: The time the feed is built, for the entry's DTSTAMP.

    Returns:
        The calendar entry.
    """
    competition = application.competition
    status, transparency, busy_status = PROPERTIES[AVAILABILITY[application.status]]
    entry = CalendarEvent()
    entry.add("uid", f"application-{application.pk}@{_domain()}")
    entry.add("dtstamp", stamp)
    entry.add("last-modified", application.modified)
    entry.add("dtstart", competition.start)
    entry.add("dtend", competition.start + competition.duration)
    entry.add("summary", competition.event.name)
    entry.add("location", _location(application))
    entry.add("description", _description(application))
    entry.add("url", f"{settings.FRONTEND_URL}/events/{competition.event_id}")
    entry.add("status", status)
    entry.add("transp", transparency)
    entry.add("x-microsoft-cdo-busystatus", busy_status)
    return entry


def render(user: User, now: datetime | None = None) -> str:
    """The user's feed as an .ics file, in their language."""
    now = now or timezone.now()
    calendar = Calendar()
    calendar.add("prodid", "-//SwissRef//Calendar feed//EN")
    calendar.add("version", "2.0")
    calendar.add("calscale", "GREGORIAN")
    calendar.add("method", "PUBLISH")
    calendar.add("x-wr-calname", "SwissRef")
    calendar.add("refresh-interval", REFRESH_INTERVAL, parameters={"VALUE": "DURATION"})
    calendar.add("x-published-ttl", REFRESH_INTERVAL)
    with translation.override(user_language(user)):
        for application in entries(user, now):
            calendar.add_component(_entry(application, now))
    return calendar.to_ical().decode()


def build(feed: CalendarFeed) -> CalendarFeed:
    """Build the feed now and save it."""
    now = timezone.now()
    feed.content = render(feed.user, now)
    feed.built = now
    feed.save(update_fields=["content", "built"])
    return feed


def changed(feed: CalendarFeed, now: datetime | None = None) -> bool:
    """Tell whether the feed may differ from the one built last.

    That is the case if it was never built, an application, its competition,
    event or invitation changed since, or a competition left the feed because
    it started more than PAST_DAYS ago.

    Args:
        feed: The feed to check.
        now: The current time. Defaults to the actual time.

    Returns:
        True if the feed has to be rebuilt.
    """
    if feed.built is None:
        return True
    built = feed.built
    applications = Application.objects.filter(user__user_id=feed.user_id)
    return applications.filter(
        Q(modified__gt=built)
        | Q(competition__modified__gt=built)
        | Q(competition__event__modified__gt=built)
        | Q(competition__invitations__sent__gt=built)
        | Q(
            competition__start__lt=window_start(now),
            competition__start__gte=window_start(built),
        )
    ).exists()


def rebuild_changed(now: datetime | None = None) -> int:
    """Rebuild the enabled feeds that changed.

    Rebuilds left waiting longer than they should, e.g. because the worker
    was down, are given up: this one covers them.

    Args:
        now: The current time. Defaults to the actual time.

    Returns:
        How many feeds were rebuilt.
    """
    now = now or timezone.now()
    CalendarFeed.objects.filter(rebuild_due__lt=now - REBUILD_DELAY).update(
        rebuild_due=None
    )
    count = 0
    for feed in CalendarFeed.objects.filter(enabled=True).select_related("user"):
        if changed(feed, now):
            build(feed)
            count += 1
    return count


def schedule_rebuild(user_ids: Iterable[int]) -> None:
    """Schedule the rebuild of the users' enabled feeds.

    The rebuild runs REBUILD_DELAY from now, once the transaction is
    committed. A feed with a rebuild already waiting is left to it, so that a
    run of invitations rebuilds each feed once.

    Args:
        user_ids: The ids of the users whose feeds to rebuild.
    """
    due = timezone.now() + REBUILD_DELAY
    CalendarFeed.objects.filter(
        user_id__in=user_ids, enabled=True, rebuild_due__isnull=True
    ).update(rebuild_due=due)
    feed_ids = list(
        CalendarFeed.objects.filter(user_id__in=user_ids, rebuild_due=due).values_list(
            "pk", flat=True
        )
    )
    if not feed_ids:
        return
    from calendars.tasks import rebuild_feeds

    transaction.on_commit(
        lambda: rebuild_feeds.apply_async(
            (feed_ids,), countdown=REBUILD_DELAY.total_seconds()
        )
    )


def rebuild_due(feed_ids: Iterable[int]) -> int:
    """Rebuild the feeds a rebuild was scheduled for.

    Each is ready for the next scheduled rebuild before it is built, so that
    a change meanwhile isn't missed.

    Args:
        feed_ids: The ids of the feeds to rebuild.

    Returns:
        How many feeds were rebuilt.
    """
    count = 0
    for feed in CalendarFeed.objects.filter(
        pk__in=feed_ids, rebuild_due__isnull=False
    ).select_related("user"):
        CalendarFeed.objects.filter(pk=feed.pk).update(rebuild_due=None)
        if feed.enabled:
            build(feed)
            count += 1
    return count
