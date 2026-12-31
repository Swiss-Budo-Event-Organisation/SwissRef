from unittest import mock

import requests
from django.test import override_settings
from django.urls import reverse

from accounts import deletion
from ref_sys.tests.factories import make_user
from shop import cycle_invoice
from shop.models import Invoice
from shop.models import Item
from shop.tasks import send_invoice
from shop.tests.fake_cycle_invoice import FakeCycleInvoice
from shop.tests.test_processing import ProcessingTestCase


@override_settings(
    CYCLE_INVOICE_TOKEN="secret",
    CYCLE_INVOICE_AUTOMATIC=True,
    SHOP_ORGANISATION_NAME="Dojo Shop",
)
class CycleInvoiceTestCase(ProcessingTestCase):
    def setUp(self):
        super().setUp()
        self.tool = FakeCycleInvoice()
        patcher = self.tool.patch()
        patcher.start()
        self.addCleanup(patcher.stop)
        self.product = self.tool.add_product()
        Item.objects.update(cycle_product=self.product)
        self.customer.first_name, self.customer.last_name = "Anna", "Koch"
        self.customer.email = "anna@example.ch"
        self.customer.save()

    def start(self, quantity=2):
        number, lines = self.place(self.line(self.small, quantity))
        self.act("start", number)
        return number, lines

    def invoice(self):
        return Invoice.objects.get()

    def retry(self):
        send_invoice.apply([self.invoice().pk])
        return self.invoice()


class SendingTests(CycleInvoiceTestCase):
    def test_a_started_order_is_invoiced_and_sent(self):
        number, _lines = self.start()
        invoice = self.invoice()
        self.assertEqual(invoice.step, "sent")
        self.assertEqual((str(invoice.amount), invoice.reference), ("80.00", "INV-1"))
        [made] = self.tool.invoices.values()
        self.assertEqual(made["status"], "open")
        self.assertEqual(made["header_text"], f"Order #{number}")
        [item] = made["items"]
        self.assertEqual(
            (item["product"], item["account"], item["quantity"], item["price"]),
            (self.product, "account-sell", "2.00", "40.00"),
        )
        [mail] = self.tool.mails
        self.assertEqual(mail["subject"], "Invoice INV-1")
        self.assertIn("Dear Anna Koch", mail["message"])
        self.assertIn("Dojo Shop", mail["message"])

    def test_the_product_and_text_of_the_users_language(self):
        german = self.tool.add_product("D - Kopfhörer")
        Item.objects.update(cycle_product_de=german)
        self.customer.account.language = "de"
        self.customer.account.save()
        self.start()
        [made] = self.tool.invoices.values()
        self.assertEqual(made["items"][0]["product"], german)
        self.assertNotEqual(self.tool.mails[0]["subject"], "Invoice INV-1")

    def test_an_item_without_a_product_passes_nothing_on(self):
        Item.objects.update(cycle_product=None)
        self.start()
        self.assertEqual(self.tool.calls, [])
        self.assertEqual(self.invoice().send_error, "no_product")

    @override_settings(CYCLE_INVOICE_TOKEN="")
    def test_without_a_token_nothing_is_called(self):
        self.start()
        self.assertEqual(self.tool.calls, [])
        self.assertEqual(self.invoice().step, "")

    def test_an_unreachable_tool_is_noted_and_tried_later(self):
        self.tool.failures[("GET", "contact")] = requests.ConnectTimeout()
        with mock.patch.object(send_invoice, "retry") as retry:
            self.start()
        retry.assert_called_once_with(countdown=60, throw=False)
        self.assertEqual(self.invoice().send_error, "unreachable")

    def test_a_refusal_is_noted_with_its_status(self):
        self.tool.failures[("POST", "contact")] = 400
        with mock.patch.object(send_invoice, "retry") as retry:
            self.start()
        retry.assert_not_called()
        invoice = self.invoice()
        self.assertEqual((invoice.send_error, invoice.send_status), ("refused", 400))

    def test_a_lost_answer_to_create_makes_no_second_draft(self):
        self.tool.failures[("POST", "invoice")] = requests.ReadTimeout()
        self.start()
        self.assertEqual(self.invoice().step, "creating")
        self.tool.failures.clear()
        self.assertEqual(self.retry().send_error, "check_draft")
        self.assertEqual(self.tool.count("POST", "invoice"), 1)

    def test_continues_where_it_stopped(self):
        self.tool.failures[("POST", "finish")] = 400
        self.start()
        self.assertEqual(self.invoice().step, "draft")
        self.tool.failures.clear()
        self.assertEqual(self.retry().step, "sent")
        self.assertEqual(len(self.tool.invoices), 1)

    def test_a_failed_e_mail_leaves_it_invoiced(self):
        self.tool.failures[("POST", "send-email")] = 400
        self.start()
        invoice = self.invoice()
        self.assertEqual((invoice.step, str(invoice.amount)), ("confirmed", "80.00"))
        self.tool.failures.clear()
        self.assertEqual(self.retry().step, "sent")
        self.assertEqual(self.tool.count("POST", "finish"), 1)

    def test_a_sent_invoice_is_not_sent_again(self):
        self.start()
        self.retry()
        self.assertEqual(len(self.tool.mails), 1)


@override_settings(CYCLE_INVOICE_AUTOMATIC=False)
class ApprovalTests(CycleInvoiceTestCase):
    def approve(self):
        self.client.force_authenticate(self.keeper)
        url = reverse("shop-invoices-send", args=[self.invoice().pk])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(url).status_code, 202)

    def listed(self):
        self.client.force_authenticate(self.keeper)
        [row] = self.client.get(reverse("shop-invoices"), {"all": 1}).data
        return row

    def test_an_invoice_stays_a_draft_until_approved(self):
        self.start()
        [made] = self.tool.invoices.values()
        self.assertEqual((made["status"], len(made["items"])), ("draft", 1))
        self.assertEqual(self.tool.mails, [])
        self.assertEqual(self.invoice().step, "draft")
        self.assertTrue(self.listed()["can_send"])

        self.approve()
        self.assertEqual((made["status"], len(self.tool.mails)), ("open", 1))
        self.assertFalse(self.listed()["can_send"])

    def test_approving_takes_the_lines_as_they_are_then(self):
        number, [line] = self.start()
        self.act(
            "shop-cancel",
            number,
            {"lines": [{"id": line, "quantity": 1}], "reason": "Torn"},
        )
        self.approve()
        [made] = self.tool.invoices.values()
        self.assertEqual(made["items"][0]["quantity"], "1.00")
        self.assertEqual(str(self.invoice().amount), "40.00")


class OpenListTests(CycleInvoiceTestCase):
    def open_rows(self):
        self.client.force_authenticate(self.keeper)
        return self.client.get(reverse("shop-invoices")).data

    def test_a_failed_e_mail_stays_listed_until_it_is_sent(self):
        self.tool.failures[("POST", "send-email")] = 400
        self.start()
        [row] = self.open_rows()
        self.assertEqual((row["send_error"], row["total"]), ("refused", row["amount"]))
        self.tool.failures.clear()
        self.retry()
        self.assertEqual(self.open_rows(), [])

    def test_an_invoice_without_products_is_no_longer_noted_once_marked(self):
        Item.objects.update(cycle_product=None)
        self.start()
        [row] = self.open_rows()
        entry = {"id": row["id"], "total": row["total"]}
        url = reverse("shop-invoices-mark")
        self.client.post(url, {"invoices": [entry]}, format="json")
        self.assertEqual(self.open_rows(), [])


class ContactTests(CycleInvoiceTestCase):
    def party(self):
        [made] = self.tool.invoices.values()
        return made["party"]

    def test_the_saved_contact_comes_first(self):
        saved = self.tool.add_contact("Someone", "Else", "other@example.ch")
        self.customer.account.cycle_contact_id = saved
        self.customer.account.save()
        self.start()
        self.assertEqual(self.party(), saved)

    def test_an_exact_name_not_a_part_of_it(self):
        self.tool.add_contact("Anna", "Kochmann", "anna.k@example.ch")
        found = self.tool.add_contact("Anna", "Koch", "anna@example.ch")
        self.start()
        self.assertEqual(self.party(), found)
        self.customer.account.refresh_from_db()
        self.assertEqual(str(self.customer.account.cycle_contact_id), found)

    def test_namesakes_are_told_apart_by_e_mail(self):
        self.tool.add_contact("Anna", "Koch", "another@example.ch")
        found = self.tool.add_contact("Anna", "Koch", "ANNA@example.ch")
        self.start()
        self.assertEqual(self.party(), found)

    def test_a_namesake_with_another_address_is_not_taken(self):
        other = self.tool.add_contact("Anna", "Koch", "another@example.ch")
        self.start()
        self.assertNotEqual(self.party(), other)

    def test_found_by_e_mail(self):
        found = self.tool.add_contact("A.", "Koch", "anna@example.ch")
        self.start()
        self.assertEqual(self.party(), found)

    def test_several_fitting_contacts_are_left_to_a_person(self):
        for _ in range(2):
            self.tool.add_contact("Anna", "Koch", "anna@example.ch")
        self.start()
        self.assertEqual(self.invoice().send_error, "contacts")
        self.assertEqual(self.tool.invoices, {})

    def test_the_saved_contact_is_forgotten_with_the_account(self):
        self.start()
        self.customer.account.refresh_from_db()
        self.customer.account.deleted = True
        self.customer.account.save()
        deletion.anonymise(self.customer)
        self.customer.account.refresh_from_db()
        self.assertIsNone(self.customer.account.cycle_contact_id)

    def test_a_new_contact_gets_no_telephone_numbers(self):
        self.start()
        body = self.tool.body("POST", "contact")
        self.assertEqual((body["phone"], body["mobile"]), ("", ""))
        self.assertEqual(body["email"], "anna@example.ch")


class CancellingTests(CycleInvoiceTestCase):
    def cancel(self, number, **data):
        self.act("shop-cancel", number, {"reason": "Torn", **data})

    def test_a_confirmed_invoice_is_reversed(self):
        number, _lines = self.start()
        self.cancel(number)
        [made] = self.tool.invoices.values()
        self.assertIsNotNone(made["cancelled_date"])
        invoice = self.invoice()
        self.assertEqual((invoice.step, str(invoice.amount)), ("cancelled", "0.00"))

    def test_a_draft_is_deleted(self):
        self.tool.failures[("POST", "finish")] = 400
        number, _lines = self.start()
        self.tool.failures.clear()
        self.cancel(number)
        self.assertEqual(self.tool.invoices, {})

    def test_a_part_is_left_to_be_credited_by_hand(self):
        number, [line] = self.start()
        self.cancel(number, lines=[{"id": line, "quantity": 1}])
        [made] = self.tool.invoices.values()
        self.assertIsNone(made["cancelled_date"])
        self.assertEqual(str(self.invoice().amount), "80.00")


class ApiTests(CycleInvoiceTestCase):
    def send(self, user):
        self.client.force_authenticate(user)
        url = reverse("shop-invoices-send", args=[self.invoice().pk])
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(url)

    def search(self, user, term="head"):
        self.client.force_authenticate(user)
        return self.client.get(reverse("shop-cycle-products"), {"search": term})

    def test_logistics_can_try_again(self):
        self.tool.failures[("POST", "finish")] = 400
        self.start()
        self.tool.failures.clear()
        self.assertEqual(self.send(make_user("plain")).status_code, 403)
        self.assertEqual(self.send(self.keeper).status_code, 202)
        self.assertEqual(self.invoice().step, "sent")

    def test_logistics_search_products(self):
        self.assertEqual(self.search(make_user("plain")).status_code, 403)
        response = self.search(self.keeper)
        self.assertEqual(response.data["results"][0]["id"], self.product)

    def test_a_failed_search_tells_no_details(self):
        self.tool.failures[("GET", "product")] = 500
        response = self.search(self.keeper)
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("500", str(response.data))

    @override_settings(CYCLE_INVOICE_TOKEN="")
    def test_not_connected(self):
        self.assertEqual(self.search(self.keeper).data["connected"], False)
        self.start()
        self.assertEqual(self.send(self.keeper).status_code, 400)

    def test_products_of_items_are_shown_to_logistics_only(self):
        url = reverse("shop-items")
        self.client.force_authenticate(make_user("plain"))
        self.assertNotIn("cycle_product", self.client.get(url).data[0])
        self.client.force_authenticate(self.keeper)
        self.assertIn("cycle_product", self.client.get(url).data[0])


class RequestTests(CycleInvoiceTestCase):
    def test_the_token_is_sent_without_following_redirects(self):
        with mock.patch("shop.cycle_invoice.requests.request") as request:
            request.return_value = self.tool.answer(302)
            with self.assertRaises(cycle_invoice.Refused):
                cycle_invoice.request("GET", "api/x/")
        kwargs = request.call_args.kwargs
        self.assertEqual(kwargs["headers"], {"Authorization": "Token secret"})
        self.assertFalse(kwargs["allow_redirects"])

    def test_later_pages_go_to_the_configured_address(self):
        pages = [
            {"results": [1], "next": "https://elsewhere.example/api/x/?offset=1"},
            {"results": [2], "next": None},
        ]
        with mock.patch("shop.cycle_invoice.requests.request") as request:
            request.side_effect = [self.tool.answer(200, page) for page in pages]
            self.assertEqual(cycle_invoice.search("api/x/", {}), [1, 2])
        self.assertEqual(request.call_args.args[1], "http://invoice.test/api/x/")
