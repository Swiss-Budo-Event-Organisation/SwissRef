"""
What the audit log records of events, competitions and grades (#144, #146).

An event is archived, deleted and restored by its status, so the log shows
those as such. Competitions also show on the page of their event; grades
show on the page of the referee who got them, where deleting and restoring
a grade (it is only marked deleted) show as such. The personal note of a
grade is only for the referee, so it is not logged.
"""

import audit
from audit import actions


def register() -> None:
    from competition.models import Competition
    from competition.models import Event
    from competition.models import Grade

    audit.register(
        Event,
        action=actions.status(
            archived=Event.Status.ARCHIVED, deleted=Event.Status.DELETED
        ),
    )
    audit.register(Competition, related="event", m2m=["category"])
    audit.register(
        Grade,
        related="referee",
        exclude=["personal_note"],
        action=actions.soft_delete,
    )
