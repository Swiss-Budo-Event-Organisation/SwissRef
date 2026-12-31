import io
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from openpyxl import load_workbook

from ref_sys.tests.factories import make_user
from shop.models import Invoice
from shop.tests.test_processing import ProcessingTestCase


class InvoicingTests(ProcessingTestCase):
    def listed(self, user=None, **params):
        self.client.force_authenticate(user or self.keeper)
        return self.client.get(reverse("shop-invoices"), params)

    def mark(self, row, **kwargs):
        self.client.force_authenticate(self.keeper)
        entry = {"id": row["id"], "total": row["total"], **kwargs}
        return self.client.post(
            reverse("shop-invoices-mark"), {"invoices": [entry]}, format="json"
        )

    def test_invoiced_from_the_start_and_credited_when_cancelled(self):
        self.correct(self.small, 2)
        number, [line] = self.place(self.line(self.small, 2))
        self.assertEqual(self.listed().data, [])
        self.act("start", number)
        [row] = self.listed().data
        self.assertEqual(
            (row["number"], row["total"], row["amount"]), (number, "80.00", "0.00")
        )

        self.assertEqual(self.mark(row, reference="2026-17").status_code, 204)
        self.assertEqual(self.listed().data, [])
        self.assertEqual(self.listed(all=1).data[0]["reference"], "2026-17")

        self.act(
            "shop-cancel",
            number,
            {"lines": [{"id": line, "quantity": 1}], "reason": "Torn"},
        )
        [row] = self.listed().data
        self.assertEqual((row["total"], row["amount"]), ("40.00", "80.00"))
        self.assertEqual(self.mark(row).status_code, 204)
        invoice = Invoice.objects.get()
        self.assertEqual(invoice.amount, Decimal("40.00"))
        self.assertEqual(invoice.reference, "2026-17")

    def test_a_changed_total_is_not_marked(self):
        number, _lines = self.place(self.line(self.small, 2))
        self.act("start", number)
        [row] = self.listed().data
        self.act("shop-cancel", number, {"reason": "None left"})
        self.assertEqual(self.mark(row).status_code, 400)
        # Cancelled before it was invoiced: nothing is left to do.
        self.assertEqual(self.listed().data, [])

    def test_prices_that_add_up_unevenly(self):
        self.item.price = Decimal("0.10")
        self.item.save()
        number, _lines = self.place(self.line(self.small), self.line(self.medium, 2))
        self.act("start", number)
        [row] = self.listed().data
        self.assertEqual(row["total"], "0.30")
        self.assertEqual(self.mark(row).status_code, 204)
        self.assertEqual(self.listed().data, [])

    def test_export(self):
        number, _lines = self.place(self.line(self.small, 2))
        self.act("start", number)
        response = self.client.get(reverse("shop-invoices-export"))
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(io.BytesIO(response.content))
        amounts, lines = workbook.worksheets
        self.assertEqual([amounts["A2"].value, amounts["H2"].value], [number, 80])
        self.assertEqual(amounts["C2"].value, "customer@example.com")
        self.assertEqual(lines["E2"].value, 2)

    def test_only_those_who_invoice(self):
        stranger = make_user("nobody")
        self.assertEqual(self.listed(stranger).status_code, 403)
        response = self.client.get(reverse("shop-invoices-export"))
        self.assertEqual(response.status_code, 403)
        response = self.client.post(reverse("shop-invoices-mark"), {}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_queries_do_not_grow_with_the_orders(self):
        def add():
            number, _lines = self.place(self.line(self.small), self.line(self.medium))
            self.act("start", number)

        def queries():
            counts = []
            for url in ("shop-invoices", "shop-invoices-export"):
                with CaptureQueriesContext(connection) as context:
                    self.assertEqual(self.client.get(reverse(url)).status_code, 200)
                counts.append(len(context))
            rows = self.listed().data
            entries = [{"id": row["id"], "total": row["total"]} for row in rows]
            with CaptureQueriesContext(connection) as context:
                url = reverse("shop-invoices-mark")
                data = {"invoices": entries}
                response = self.client.post(url, data, format="json")
            self.assertEqual(response.status_code, 204, response.data)
            counts.append(len(context))
            Invoice.objects.update(amount=0)
            return counts

        add()
        queries()  # Loads the permissions of the user.
        add()
        few = queries()
        for _ in range(5):
            add()
        self.assertEqual(queries(), few)
