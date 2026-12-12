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
