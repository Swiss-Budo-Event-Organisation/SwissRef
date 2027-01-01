"""
What the audit log records of events, competitions, grades, invitations,
accommodation offers and requests, and applications (#144, #146, #147).

An event is archived, deleted and restored by its status, so the log shows
those as such. Competitions also show on the page of their event; grades
show on the page of the user who got them, where deleting and restoring
a grade (it is only marked deleted) show as such. The personal note of a
grade is only for the referee, so it is not logged.
"""

import audit
from audit import actions


def register() -> None:
    """Register the models of competition with the audit log."""
    from competition.models import Accommodation
    from competition.models import AccommodationRequest
    from competition.models import Application
    from competition.models import Competition
    from competition.models import ContestFeedback
    from competition.models import Event
    from competition.models import Expense
    from competition.models import ExpenseDay
    from competition.models import ExpenseSettings
    from competition.models import Grade
    from competition.models import Invitation
    from competition.models import InvitedReferee

    audit.register(
        Event,
        action=actions.status(
            archived=Event.Status.ARCHIVED, deleted=Event.Status.DELETED
        ),
    )
    audit.register(Competition, related="event", m2m=["category"])
    audit.register(
        Grade,
        related="referee.user",
        exclude=["personal_note"],
        action=actions.soft_delete,
    )
    audit.register(
        ContestFeedback,
        related="referee.user",
        exclude=["client_id"],
        action=actions.soft_delete,
    )
    audit.register(Invitation, related="competition")
    audit.register(InvitedReferee, related=lambda row: row.invitation.competition)
    audit.register(Accommodation, related="event")
    audit.register(AccommodationRequest, related="event")
    audit.register(Application, related="competition")
    audit.register(Expense, related="event")
    audit.register(ExpenseDay, related=lambda row: row.expense.event)
    audit.register(ExpenseSettings, related="event")
