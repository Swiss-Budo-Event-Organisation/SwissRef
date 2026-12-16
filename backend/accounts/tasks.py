from datetime import timedelta

from celery import Task
from celery import shared_task
from django.core import mail
from django.utils import timezone

from accounts.models import PENDING_DAYS
from accounts.models import UNCONFIRMED_HOURS
from helper import mail as mailing


@shared_task(bind=True)
def send_plain_mail(
    self: Task,
    subject: str,
    body: str,
    to: list[str],
    html: str = "",
    reply_to: list[str] | None = None,
) -> None:
    """Send one e-mail to each recipient.

    It is the plain text, with the HTML version as an alternative if there is
    one. Each recipient gets theirs on its own, so one address that fails does
    not lose the others; the task tries again, with a longer wait each time,
    for those that failed. The name stays for the tasks queued before.

    Args:
        self: The task.
        subject: The subject line.
        body: The plain text.
        to: The recipients' addresses.
        html: The HTML version, if any.
        reply_to: The addresses answers go to, if not the sender's.
    """
    messages = []
    for address in to:
        message = mail.EmailMultiAlternatives(
            subject, body, to=[address], reply_to=reply_to
        )
        if html:
            message.attach_alternative(html, "text/html")
        messages.append(message)
    failed = mailing.send_each(messages)
    if failed and self.request.retries < mailing.MAX_RETRIES:
        raise self.retry(
            args=(subject, body, mailing.recipients(failed), html),
            kwargs={"reply_to": reply_to},
            countdown=mailing.retry_delay(self.request.retries),
        )


@shared_task
def send_pending_digest(frequency: str) -> int:
    """The daily or weekly digest of accounts awaiting approval."""
    from accounts.emails import notify_staff

    return notify_staff(frequency)


@shared_task
def delete_expired_email_changes() -> int:
    """Forget the new addresses not confirmed before their link expired.

    The users keep their current address.

    Returns:
        How many addresses were forgotten.
    """
    import audit
    from accounts.models import Account
    from accounts.tokens import CONFIRMATION_MAX_AGE

    return audit.bulk_update(
        Account.objects.filter(
            pending_email_sent__lt=timezone.now() - CONFIRMATION_MAX_AGE
        ),
        pending_email="",
        pending_email_sent=None,
    )


@shared_task
def delete_expired_registrations() -> int:
    """Delete the registrations that were not handled in time.

    These are the registrations not approved within PENDING_DAYS days, and
    those whose address was not confirmed within UNCONFIRMED_HOURS hours.

    Returns:
        How many registrations were deleted.
    """
    from accounts import deletion
    from accounts.models import registrations
    from accounts.models import unconfirmed_registrations

    now = timezone.now()
    not_approved = registrations().filter(
        date_joined__lt=now - timedelta(days=PENDING_DAYS)
    )
    not_confirmed = unconfirmed_registrations().filter(
        date_joined__lt=now - timedelta(hours=UNCONFIRMED_HOURS)
    )
    expired = {*not_approved, *not_confirmed}
    return deletion.delete_registrations(expired)


@shared_task
def anonymise_deleted_accounts() -> int:
    """Anonymise the accounts deleted a year ago or earlier.

    Runs monthly. See accounts.deletion for what is removed.

    Returns:
        How many accounts were anonymised.
    """
    from accounts.deletion import anonymise_deleted_accounts

    return anonymise_deleted_accounts()


@shared_task
def clear_expired_sessions() -> int:
    """Delete the expired sessions.

    Allauth's records of them, with the address and browser they were used
    from, go too.

    Returns:
        How many records were deleted.
    """
    from importlib import import_module

    from allauth.usersessions.internal.flows.sessions import clear_expired
    from django.conf import settings

    import_module(settings.SESSION_ENGINE).SessionStore.clear_expired()
    return clear_expired()
