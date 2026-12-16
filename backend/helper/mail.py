"""Sending e-mails from background tasks: one by one, so that one failure does
not lose the others, and retried for the recipients that failed."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING

from django.core import mail

if TYPE_CHECKING:
    from django.core.mail import EmailMessage

logger = logging.getLogger(__name__)

#: How often a task tries again for the recipients that failed.
MAX_RETRIES = 5


def send_each(messages: Iterable[EmailMessage]) -> list[EmailMessage]:
    """Send e-mails over one connection, each on its own.

    A message that fails does not stop the others.

    Args:
        messages: The e-mails.

    Returns:
        The e-mails that could not be sent.
    """
    connection = mail.get_connection()
    failed = []
    for message in messages:
        try:
            connection.send_messages([message])
        except Exception:
            logger.warning("E-mail to %s was not sent.", message.to, exc_info=True)
            failed.append(message)
    return failed


def retry_delay(retries: int) -> int:
    """How long to wait before the next try.

    Args:
        retries: How often the task was tried again already.

    Returns:
        The seconds: one minute, then twice as long each time, at most an hour.
    """
    return min(60 * 2**retries, 3600)


def recipients(messages: Iterable[EmailMessage]) -> list[str]:
    """The addresses the e-mails go to.

    Args:
        messages: The e-mails.

    Returns:
        The addresses.
    """
    return [address for message in messages for address in message.to]
