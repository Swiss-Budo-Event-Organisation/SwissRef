"""
What the audit log records of events and competitions (#144).

An event is archived, deleted and restored by its status, so the log shows
those as such. Competitions show on the page of their event as well.
"""

import audit
from audit import actions


def register() -> None:
    from competition.models import Competition
    from competition.models import Event

    audit.register(
        Event,
        action=actions.status(
            archived=Event.Status.ARCHIVED, deleted=Event.Status.DELETED
        ),
    )
    audit.register(Competition, related="event", m2m=["category"])
