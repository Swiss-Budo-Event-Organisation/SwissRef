from unittest import mock

from shop.connector import Refused
from shop.connector import Unreachable
from shop.models import Invoice
from shop.tasks import send_invoice
from shop.tests.test_processing import ProcessingTestCase


class ConnectorTests(ProcessingTestCase):
    def setUp(self):
        super().setUp()
        self.connection = mock.Mock()
        self.connection.send.return_value = "2026-17"
        for module in ("shop.invoicing", "shop.tasks"):
            patcher = mock.patch(f"{module}.connector", return_value=self.connection)
            patcher.start()
            self.addCleanup(patcher.stop)

    def start(self) -> Invoice:
        number, _lines = self.place(self.line(self.small, 2))
        self.act("start", number)
        return Invoice.objects.get()

    def test_a_started_order_is_sent_and_marked(self):
        invoice = self.start()
        self.connection.send.assert_called_once()
        self.assertEqual((str(invoice.amount), invoice.reference), ("80.00", "2026-17"))
        self.assertIsNotNone(invoice.invoiced)

    def test_tried_again_later_while_the_tool_is_unreachable(self):
        self.connection.send.side_effect = Unreachable("Timeout")
        with mock.patch.object(send_invoice, "retry") as retry:
            invoice = self.start()
        retry.assert_called_once_with(countdown=60, throw=False)
        self.assertEqual((invoice.invoiced, invoice.send_error), (None, "Timeout"))

    def test_stays_open_after_the_last_try(self):
        with mock.patch.object(send_invoice, "delay"):
            invoice = self.start()
        self.connection.send.side_effect = Unreachable("Timeout")
        self.assertFalse(send_invoice.apply([invoice.pk], retries=5).get())
        invoice.refresh_from_db()
        self.assertEqual((invoice.invoiced, invoice.send_error), (None, "Timeout"))

    def test_a_refused_invoice_is_not_tried_again(self):
        self.connection.send.side_effect = Refused("No address")
        with mock.patch.object(send_invoice, "retry") as retry:
            invoice = self.start()
        retry.assert_not_called()
        self.assertEqual((invoice.invoiced, invoice.send_error), (None, "No address"))

    def test_an_invoice_is_not_sent_twice(self):
        invoice = self.start()
        self.assertFalse(send_invoice.apply([invoice.pk]).get())
        self.connection.send.assert_called_once()


class WithoutConnectionTests(ProcessingTestCase):
    def test_nothing_is_queued(self):
        number, _lines = self.place(self.line(self.small, 2))
        with mock.patch.object(send_invoice, "delay") as delay:
            self.act("start", number)
        delay.assert_not_called()
        self.assertIsNone(Invoice.objects.get().invoiced)
