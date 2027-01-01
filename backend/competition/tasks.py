from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from celery import Task
from celery import shared_task
from django.core import mail

from helper import mail as mailing

if TYPE_CHECKING:
    from competition.models import Event


def _only(messages: list[mail.EmailMessage], only: list[str] | None) -> list:
    """Keep the e-mails to the addresses, all of them if none are given."""
    if only is None:
        return messages
    return [m for m in messages if set(m.to) & set(only)]


@shared_task(bind=True)
def send_invitation_mails(
    self: Task, invitation_id: int, only: list[str] | None = None
) -> None:
    """E-mail a sent invitation to everyone it concerns.

    Each e-mail goes out on its own. The task tries again, with a longer wait
    each time, for the addresses that failed (`only` when it does).

    Args:
        self: The task.
        invitation_id: The id of the invitation.
        only: The addresses to write to, everyone if left out.
    """
    from competition.invitations import invitation_mails
    from competition.models import Invitation

    invitation = Invitation.objects.select_related(
        "competition__event__location__address", "sender__account"
    ).get(pk=invitation_id)
    failed = mailing.send_each(_only(invitation_mails(invitation), only))
    if failed and self.request.retries < mailing.MAX_RETRIES:
        raise self.retry(
            args=(invitation_id, mailing.recipients(failed)),
            countdown=mailing.retry_delay(self.request.retries),
        )


@shared_task(bind=True)
def send_accommodation_mails(
    self: Task,
    event_id: int,
    sender_id: int | None,
    user_ids: list[int],
    emails: list[str],
    message: str = "",
    only: list[str] | None = None,
) -> None:
    """E-mail the booking list of an event to the users and addresses.

    See competition.accommodation.request_mails. It takes plain values: the
    e-mail is not saved. Each e-mail goes out on its own, and the task tries
    again, with a longer wait each time, for the addresses that failed.

    Args:
        self: The task.
        event_id: The id of the event.
        sender_id: The id of the user who sends it.
        user_ids: The ids of the users to write to.
        emails: Further addresses.
        message: The sender's message.
        only: The addresses to write to, everyone if left out.
    """
    from django.contrib.auth.models import User

    from competition.accommodation import request_mails
    from competition.models import Event

    event = Event.objects.filter(pk=event_id).first()
    if event is None:
        return
    sender = User.objects.select_related("account").filter(pk=sender_id).first()
    users = User.objects.select_related("account").filter(pk__in=user_ids)
    messages = _only(request_mails(event, sender, users, emails, message), only)
    failed = mailing.send_each(messages)
    if failed and self.request.retries < mailing.MAX_RETRIES:
        raise self.retry(
            args=(event_id, sender_id, user_ids, emails, message),
            kwargs={"only": mailing.recipients(failed)},
            countdown=mailing.retry_delay(self.request.retries),
        )


# Events are archived this many months after they ended.
ARCHIVE_AFTER_MONTHS = 6


def months_before(moment: datetime, months: int) -> datetime:
    """Go back a number of months.

    Args:
        moment: The moment.
        months: How many months to go back.

    Returns:
        The same day and time `months` months earlier, the last day of the
        month if that month is shorter.
    """
    import calendar

    month = moment.month - months
    year = moment.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


@shared_task
def archive_past_events() -> int:
    """Archive the events that are over and recorded.

    The events ended ARCHIVE_AFTER_MONTHS months ago or longer and their
    attendance is recorded (see competition.past_events). Deleted and
    archived events stay as they are. Runs weekly, see CELERY_BEAT_SCHEDULE.

    Returns:
        How many were archived.
    """
    from django.db.models.functions import Coalesce
    from django.utils import timezone

    import audit
    from competition.models import Event
    from competition.past_events import past_events

    cutoff = months_before(timezone.now(), ARCHIVE_AFTER_MONTHS)
    events = (
        past_events()
        .exclude(status=Event.Status.ARCHIVED)
        .alias(ended=Coalesce("end", "start"))
        .filter(ended__lte=cutoff, attendance_complete=True)
    )
    return audit.bulk_update(
        Event.objects.filter(pk__in=list(events.values_list("pk", flat=True))),
        status=Event.Status.ARCHIVED,
        modified=timezone.now(),
    )


# Deleted events, grades and exams are deleted for good this long after they
# were deleted. Deleted accounts are anonymised after the same time (see
# accounts.deletion).
PRUNE_AFTER_DAYS = 365


def delete_event(event: Event) -> None:
    """Delete the event for good.

    Its competitions, applications, invitations, accommodations and grades go
    too. Exams taken at it stay, without the competition. Addresses of its
    accommodations go too, unless something else uses them.

    Args:
        event: The event.
    """
    from django.db import transaction

    from competition.models import Application
    from helper.models import Address

    with transaction.atomic():
        addresses = set(event.accommodations.values_list("address_id", flat=True))
        # Applications protect their competition, requests their
        # accommodation.
        Application.objects.filter(competition__event=event).delete()
        event.accommodation_requests.all().delete()
        event.delete()
        for address in addresses:
            Address.objects.delete_unused(address)


@shared_task
def prune_deleted() -> dict[str, int]:
    """Delete for good what was deleted long ago.

    Runs monthly. It deletes the events, grades, exams and contest feedback deleted
    PRUNE_AFTER_DAYS days ago or earlier.

    Returns:
        How many were deleted of each kind.
    """
    from datetime import timedelta

    from django.utils import timezone

    from competition.models import ContestFeedback
    from competition.models import Event
    from competition.models import Grade
    from helper.models import Address
    from referee.models import Examination

    cutoff = timezone.now() - timedelta(days=PRUNE_AFTER_DAYS)
    exams = Examination.all_objects.filter(deleted_at__lte=cutoff)
    addresses = set(exams.exclude(address=None).values_list("address_id", flat=True))
    pruned = {"exams": exams.delete()[1].get(Examination._meta.label, 0)}
    for address in addresses:
        Address.objects.delete_unused(address)
    grades = Grade.all_objects.filter(deleted_at__lte=cutoff)
    pruned["grades"] = grades.delete()[1].get(Grade._meta.label, 0)
    feedback = ContestFeedback.all_objects.filter(deleted_at__lte=cutoff)
    pruned["feedback"] = feedback.delete()[1].get(ContestFeedback._meta.label, 0)
    events = Event.objects.filter(status=Event.Status.DELETED, deleted_at__lte=cutoff)
    pruned["events"] = 0
    for event in events:
        delete_event(event)
        pruned["events"] += 1
    return pruned
