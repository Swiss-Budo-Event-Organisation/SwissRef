import json
import logging

import requests
from celery import Task
from celery import shared_task
from django.conf import settings
from pywebpush import WebPushException
from pywebpush import webpush

from helper import mail as mailing
from push.endpoints import is_allowed

logger = logging.getLogger(__name__)

# How long a push service keeps a message for a device that is offline.
TIME_TO_LIVE = 24 * 60 * 60

# Answers of a push service for subscriptions that no longer exist.
GONE = {404, 410}

# Answers that say to try again later.
TRANSIENT = {408, 429} | set(range(500, 600))


# Seconds a push service has to answer.
TIMEOUT = 10


class NoRedirectSession(requests.Session):
    """A session that does not follow redirects: a push service answers itself."""

    def request(self, *args, **kwargs):
        """Send the request without following redirects."""
        kwargs["allow_redirects"] = False
        return super().request(*args, **kwargs)


@shared_task(bind=True)
def send_push(self: Task, subscriptions: list[int], payload: dict) -> int:
    """Send the notification to the subscriptions.

    Subscriptions the push service no longer knows are deleted (see
    push.notify). Those the push service could not be reached for, or that
    answered with a server error or "too many requests", are tried again with
    a longer wait each time, and only those.

    Args:
        self: The task.
        subscriptions: The ids of the subscriptions.
        payload: The notification as the service worker gets it.

    Returns:
        How many notifications were sent.
    """
    from push.models import PushSubscription

    data = json.dumps(payload)
    sent = 0
    retry = []
    session = NoRedirectSession()
    for subscription in PushSubscription.objects.filter(pk__in=subscriptions):
        if not is_allowed(subscription.endpoint):
            # Saved before only push services were accepted.
            logger.warning(
                "Push subscription %s of %s is not a known push service, deleted.",
                subscription.pk,
                subscription.user,
            )
            subscription.delete()
            continue
        try:
            webpush(
                subscription_info=subscription.info,
                data=data,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                # A new dict each time: webpush adds the audience to it.
                vapid_claims={"sub": settings.VAPID_SUBJECT},
                ttl=TIME_TO_LIVE,
                timeout=TIMEOUT,
                requests_session=session,
            )
        except WebPushException as error:
            response = error.response
            if response is not None and response.status_code in GONE:
                subscription.delete()
            else:
                if response is None or response.status_code in TRANSIENT:
                    retry.append(subscription.pk)
                logger.warning(
                    "Push to subscription %s of %s failed (HTTP %s), keeping it: %s",
                    subscription.pk,
                    subscription.user,
                    response.status_code if response is not None else "-",
                    error.message,
                )
        else:
            sent += 1
    if retry and self.request.retries < mailing.MAX_RETRIES:
        raise self.retry(
            args=(retry, payload), countdown=mailing.retry_delay(self.request.retries)
        )
    return sent


@shared_task
def remind_open_attendance() -> int:
    """Daily: remind head referees of open attendance (see push.notify)."""
    from push import notify

    return notify.attendance_open()


@shared_task
def notify_weekly_invitations() -> int:
    """Notify the referees of their invitations of the week, one batch at a time.

    Runs on Mondays, every 10 minutes from 8 to 10 o'clock, for the next
    batch each time (see push.notify.WEEKLY_BATCHES).

    Returns:
        The number of referees notified.
    """
    from django.utils import timezone

    from push import notify

    now = timezone.localtime()
    part = ((now.hour - 8) * 60 + now.minute) // 10
    if not 0 <= part < notify.WEEKLY_BATCHES:
        return 0
    return notify.weekly_invitations(now.date(), part)


@shared_task
def remind_due_invitations() -> int:
    """Daily: remind invitors of invitations not sent in time."""
    from push import notify

    return notify.invitations_due()


@shared_task
def notify_invited(application_ids: list[int]) -> int:
    """Tell the referees of these applications that they are invited.

    Args:
        application_ids: The ids of the applications that were invited.

    Returns:
        The number of users notified.
    """
    from push import notify

    return notify.invited(_applications(application_ids))


@shared_task
def notify_status_changed(application_ids: list[int], by_id: int | None = None) -> int:
    """Tell the referees that the status of their applications changed.

    Args:
        application_ids: The ids of the applications that changed.
        by_id: The id of the user who changed them, who is not told.

    Returns:
        The number of users notified.
    """
    from django.contrib.auth.models import User

    from push import notify

    by = User.objects.filter(pk=by_id).first() if by_id is not None else None
    return notify.status_changed_all(_applications(application_ids), by=by)


@shared_task
def notify_accounts_pending() -> int:
    """Tell the approvers that registrations await approval."""
    from push import notify

    return notify.accounts_pending()


def _applications(application_ids: list[int]) -> list:
    """The applications with what the notifications need, in few queries."""
    from competition.models import Application

    return list(
        Application.objects.filter(pk__in=application_ids)
        .order_by("pk")
        .select_related("user__user__account", "competition__event")
    )


@shared_task
def notify_expenses_requested(expense_ids: list[int]) -> int:
    """Ask the referees of these expense rows to confirm them.

    Looking up who gets what and writing the messages happens here, not in
    the request that asked.

    Args:
        expense_ids: The ids of the rows asked.

    Returns:
        The number of users notified.
    """
    from competition.models import Expense
    from push import notify

    rows = Expense.objects.filter(pk__in=expense_ids).select_related(
        "event", "referee__user__account"
    )
    return notify.expenses_requested(rows)


@shared_task
def notify_expenses_changed(expense_id: int) -> int:
    """Tell the head referees and invitors that a referee changed their row.

    Args:
        expense_id: The id of the row.

    Returns:
        The number of users notified.
    """
    from competition.models import Expense
    from push import notify

    expense = (
        Expense.objects.filter(pk=expense_id)
        .select_related("event", "referee__user")
        .first()
    )
    return notify.expenses_changed(expense) if expense else 0
