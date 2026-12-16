from celery import shared_task


@shared_task
def rebuild_changed_feeds() -> int:
    """Nightly: rebuild the calendar feeds that changed, see CELERY_BEAT_SCHEDULE."""
    from calendars.feed import rebuild_changed

    return rebuild_changed()


@shared_task
def rebuild_feeds(feed_ids: list[int]) -> int:
    """Rebuild the feeds scheduled after an invitation was sent."""
    from calendars.feed import rebuild_due

    return rebuild_due(feed_ids)


@shared_task
def build_feed(feed_id: int) -> int:
    """Build the feed of a user who just turned it on.

    Args:
        feed_id: The id of the feed.

    Returns:
        How many feeds were built: 0 if it was turned off again.
    """
    from calendars.feed import build
    from calendars.models import CalendarFeed

    feed = (
        CalendarFeed.objects.select_related("user")
        .filter(pk=feed_id, enabled=True)
        .first()
    )
    if feed is None:
        return 0
    build(feed)
    return 1
