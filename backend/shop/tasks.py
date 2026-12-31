"""Background tasks of the shop."""

from __future__ import annotations

import logging

from celery import Task
from celery import shared_task
from django.db import transaction
from django.utils import timezone

import audit
from helper import mail as mailing
from shop.connector import Refused
from shop.connector import Unreachable
from shop.connector import connector

logger = logging.getLogger(__name__)


@shared_task(bind=True)
def send_invoice(self: Task, invoice_id: int) -> bool:
    """Send an invoice through the connection to the invoicing tool.

    A tool that cannot be reached is tried again with a longer wait each time.
    What goes wrong is noted on the invoice, which stays open.

    Args:
        self: The task.
        invoice_id: The id of the invoice.

    Returns:
        Whether it was sent now.
    """
    from shop.invoicing import invoices
    from shop.models import Invoice
    from shop.models import Order

    connection = connector()
    if connection is None:
        return False
    try:
        with transaction.atomic():
            # Locking the order keeps its total from changing meanwhile.
            orders = Order.objects.filter(invoice__pk=invoice_id)
            list(orders.select_for_update(of=("self",)))
            invoice = invoices(False).filter(pk=invoice_id).first()
            # Marked by hand meanwhile, or all of it was cancelled.
            if invoice is None or invoice.invoiced or not invoice.total:
                return False
            invoice.reference = connection.send(invoice)
            invoice.amount = invoice.total
            invoice.invoiced = timezone.now()
            invoice.send_error = ""
            audit.bulk_save(
                [invoice], ["amount", "reference", "invoiced", "send_error"]
            )
    except (Unreachable, Refused) as error:
        logger.warning("Invoice %s was not sent: %s", invoice_id, error)
        Invoice.objects.filter(pk=invoice_id).update(send_error=str(error)[:200])
        if (
            isinstance(error, Unreachable)
            and self.request.retries < mailing.MAX_RETRIES
        ):
            # Without raising, which would undo the task's transaction and
            # with it the note of the error.
            self.retry(countdown=mailing.retry_delay(self.request.retries), throw=False)
        return False
    return True
