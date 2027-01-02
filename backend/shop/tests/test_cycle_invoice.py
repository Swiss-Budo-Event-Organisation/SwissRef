from unittest import mock

import requests
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from accounts import deletion
from audit.models import LogEntry
from helper.models import Address
from ref_sys.tests.factories import grant
from ref_sys.tests.factories import make_user
from referee.models import Referee
from shop import cycle_invoice
from shop import cycle_login
from shop.models import Invoice
from shop.models import Item
from shop.models import OrderLine
from shop.models import VatRate
from shop.tasks import send_invoice
from shop.tests.fake_cycle_invoice import FakeCycleInvoice
from shop.tests.test_processing import ProcessingTestCase


@override_settings(
    CYCLE_INVOICE_USERNAME="swissref-shop",
    CYCLE_INVOICE_PASSWORD="secret",
    CYCLE_INVOICE_AUTOMATIC=True,
    SHOP_ORGANISATION_NAME="Dojo Shop",
)
class CycleInvoiceTestCase(ProcessingTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.tool = FakeCycleInvoice()
        patcher = self.tool.patch()
        patcher.start()
        self.addCleanup(patcher.stop)
        self.product = self.tool.add_product()
        # VAT is not passed on yet.
        VatRate.objects.update(rate=0)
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

    @override_settings(CYCLE_INVOICE_PASSWORD="")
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


@override_settings(CYCLE_INVOICE_AUTOMATIC=False)
class OverlappingRunTests(CycleInvoiceTestCase):
    def approve_during(self, part):
        """Approve, and let a second approval's task run during the call."""
        self.start()
        answer = self.tool.invoice
        second = []

        def during(method, key, action, body):
            response = answer(method, key, action, body)
            if action == part and not second:
                second.append(True)
                send_invoice.apply([self.invoice().pk, True])
            return response

        # The second one finds the invoice taken and asks to be run later.
        with (
            mock.patch.object(self.tool, "invoice", during),
            mock.patch.object(send_invoice, "apply_async") as later,
        ):
            send_invoice.apply([self.invoice().pk, True])
        later.assert_called_once()
        send_invoice.apply(later.call_args.args[0])

    def test_a_second_approval_during_the_sending_sends_nothing(self):
        self.approve_during("send-email")
        self.assertEqual(len(self.tool.mails), 1)
        self.assertEqual(self.invoice().step, "sent")

    def test_a_run_that_waited_does_not_repeat_a_send_without_answer(self):
        self.start()
        self.tool.failures[("POST", "send-email")] = requests.ReadTimeout()
        send_invoice.apply([self.invoice().pk, True])
        self.tool.failures.clear()
        send_invoice.apply([self.invoice().pk, True, True])
        self.assertEqual(self.tool.mails, [])
        # Trying again by hand still does.
        send_invoice.apply([self.invoice().pk, True])
        self.assertEqual(len(self.tool.mails), 1)

    def test_a_second_approval_during_the_confirming_reopens_nothing(self):
        self.approve_during("finish")
        self.assertEqual(self.tool.count("POST", "reset-to-draft"), 0)
        self.assertEqual(len(self.tool.mails), 1)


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


class LineTests(CycleInvoiceTestCase):
    def made(self):
        [made] = self.tool.invoices.values()
        return made

    def draft(self, *lines):
        """Start an order whose invoice stays a draft."""
        self.tool.failures[("POST", "finish")] = 400
        number, ids = self.place(*lines)
        self.act("start", number)
        self.tool.failures.clear()
        return number, ids

    def quantities(self):
        return sorted(item["quantity"] for item in self.made()["items"])

    def cancel_one(self, number, line, quantity=1):
        data = {"lines": [{"id": line, "quantity": quantity}], "reason": "Torn"}
        self.act("shop-cancel", number, data)

    def test_a_repeated_try_adds_nothing_twice(self):
        self.draft(self.line(self.small, 2))
        self.assertEqual(self.retry().step, "sent")
        self.assertEqual(self.quantities(), ["2.00"])
        self.assertEqual(self.tool.count("PATCH"), 1)

    def test_a_changed_quantity_is_patched_on_the_line(self):
        number, [line] = self.draft(self.line(self.small, 2))
        self.cancel_one(number, line)
        self.retry()
        self.assertEqual(self.quantities(), ["1.00"])
        self.assertEqual(self.tool.body("PATCH", "document-item"), {"quantity": "1.00"})
        self.assertEqual(self.tool.count("DELETE"), 0)

    def test_a_line_of_which_nothing_is_left_is_removed(self):
        number, [small, _medium] = self.draft(
            self.line(self.small, 2), self.line(self.medium)
        )
        self.cancel_one(number, small, 2)
        self.retry()
        self.assertEqual(self.quantities(), ["1.00"])
        self.assertEqual(self.tool.count("DELETE", "document-item"), 1)

    def test_a_missing_line_is_added_however_patching_works(self):
        for replaces in (False, True):
            with self.subTest(replaces=replaces):
                self.tool.invoices.clear()
                Invoice.objects.all().delete()
                self.tool.replaces = replaces
                self.draft(self.line(self.small, 2), self.line(self.medium))
                del self.made()["items"][0]
                self.assertEqual(self.retry().step, "sent")
                self.assertEqual(self.quantities(), ["1.00", "2.00"])

    def test_lines_that_differ_afterwards_are_not_confirmed(self):
        real = self.tool.total

        def rounded(invoice):
            real(invoice)
            invoice["total_sum"] = "1.00"

        self.tool.total = rounded
        self.start()
        self.assertEqual(self.invoice().send_error, "mismatch")
        self.assertEqual(self.tool.count("POST", "finish"), 0)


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

    def test_found_by_e_mail(self):
        found = self.tool.add_contact("A.", "Koch", "anna@example.ch")
        self.start()
        self.assertEqual(self.party(), found)

    def test_an_only_namesake_with_another_address_is_chosen_by_a_person(self):
        self.tool.add_contact("Anna", "Koch", "another@example.ch")
        self.start()
        self.assertEqual(self.invoice().send_error, "contacts")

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

    def test_a_long_postal_code_is_cut_to_what_the_tool_takes(self):
        address = Address.objects.create(
            street="High Street", area_code="123456789012345", city="Bern"
        )
        Referee.objects.update_or_create(
            user=self.customer, defaults={"address": address}
        )
        self.start()
        self.assertEqual(self.tool.body("POST", "contact")["zip_code"], "123456789012")
        self.assertEqual(self.invoice().send_error, "")


class ChoosingContactTests(CycleInvoiceTestCase):
    def setUp(self):
        super().setUp()
        self.first = self.tool.add_contact("Anna", "Koch", "anna@example.ch")
        self.tool.add_contact("Anna", "Koch", "anna@example.ch")
        self.start()

    def url(self):
        return reverse("shop-invoices-contact", args=[self.invoice().pk])

    def choose(self, contact):
        self.client.force_authenticate(self.keeper)
        with self.captureOnCommitCallbacks(execute=True):
            data = {"contact": contact}
            return self.client.post(self.url(), data, format="json")

    def test_the_contacts_that_fit_are_listed(self):
        self.client.force_authenticate(self.keeper)
        response = self.client.get(self.url())
        self.assertEqual(len(response.data["contacts"]), 2)

    def test_the_one_chosen_is_taken_and_kept(self):
        self.assertEqual(self.choose(self.first).status_code, 202)
        [made] = self.tool.invoices.values()
        self.assertEqual(made["party"], self.first)
        self.assertFalse(self.invoice().new_contact)

    def test_a_new_one_can_be_made_instead(self):
        self.choose(None)
        [made] = self.tool.invoices.values()
        self.assertEqual(len(self.tool.contacts), 3)
        self.assertNotEqual(made["party"], self.first)
        self.assertTrue(self.invoice().new_contact)

    def test_only_a_contact_that_fits_can_be_chosen(self):
        other = self.tool.add_contact("Ben", "Muster", "ben@example.ch")
        self.assertEqual(self.choose(other).status_code, 400)

    def test_only_logistics_see_contacts(self):
        self.client.force_authenticate(make_user("plain"))
        self.assertEqual(self.client.get(self.url()).status_code, 403)


class SettingContactTests(CycleInvoiceTestCase):
    ID = "d919ebf1-c511-4ebe-9608-b08856791965"

    def url(self):
        return reverse("shop-invoices-contact", args=[self.invoice().pk])

    def put(self, contact, user=None):
        self.client.force_authenticate(user or self.keeper)
        return self.client.put(self.url(), {"contact": contact}, format="json")

    def row(self):
        self.client.force_authenticate(self.keeper)
        [row] = self.client.get(reverse("shop-invoices"), {"all": 1}).data
        return row

    def saved(self):
        self.customer.account.refresh_from_db()
        return self.customer.account.cycle_contact_id

    @override_settings(CYCLE_INVOICE_PASSWORD="")
    def test_set_and_cleared_without_a_connection_and_logged(self):
        self.start()
        self.assertEqual(self.put(self.ID).status_code, 204)
        self.assertEqual(self.row()["contact_id"], self.ID)
        entry = next(
            e
            for e in LogEntry.objects.order_by("-pk")
            if any(c["field"] == "cycle_contact_id" for c in e.changes)
        )
        self.assertEqual(entry.actor, self.keeper)
        self.assertEqual(self.put(None).status_code, 204)
        self.assertIsNone(self.saved())

    def test_only_an_id_is_taken(self):
        self.start()
        self.assertEqual(self.put("anna").status_code, 400)

    def test_only_those_who_invoice_may_read_or_write_it(self):
        self.start()
        plain = make_user("plain")
        viewer = make_user("viewer")
        grant(viewer, "shop.view_invoice")
        for user in (plain, viewer):
            self.assertEqual(self.put(None, user).status_code, 403)
        self.client.force_authenticate(viewer)
        [row] = self.client.get(reverse("shop-invoices"), {"all": 1}).data
        self.assertNotIn("contact_id", row)

    def test_an_invoice_passed_on_keeps_its_contact(self):
        self.start()
        self.assertFalse(self.row()["keeps_contact"])
        self.put(self.ID)
        self.assertTrue(self.row()["keeps_contact"])

    def test_after_clearing_the_contact_is_looked_up_again(self):
        found = self.tool.add_contact("Anna", "Koch", "anna@example.ch")
        self.put_saved(self.ID)
        self.start()
        self.assertEqual(str(self.saved()), found)

    def put_saved(self, contact):
        self.customer.account.cycle_contact_id = contact
        self.customer.account.save()

    def test_setting_it_clears_the_error_about_it(self):
        for _ in range(2):
            self.tool.add_contact("Anna", "Koch", "anna@example.ch")
        self.start()
        self.put(self.ID)
        self.assertEqual(self.row()["send_error"], "")

    def test_contacts_are_searched_by_last_name(self):
        self.tool.add_contact("Anna", "Koch", "anna@example.ch")
        self.client.force_authenticate(self.keeper)
        url = reverse("shop-cycle-contacts")
        response = self.client.get(url, {"search": "koc"})
        self.assertEqual(response.data["results"][0]["last_name"], "Koch")
        self.client.force_authenticate(make_user("plain"))
        self.assertEqual(self.client.get(url).status_code, 403)


class LoginTests(CycleInvoiceTestCase):
    def read_product(self):
        cycle_invoice.request("GET", f"api/product/product/{self.product}/")

    def test_signs_in_once_and_keeps_the_tokens_encrypted(self):
        self.start()
        self.assertEqual((self.tool.logins, self.tool.refreshed), (1, 0))
        self.assertEqual(cycle_login.tokens(), ("access-1", "refresh-1"))
        self.assertNotIn("access-1", str(cache.get(cycle_login._key("tokens"))))

    def test_the_username_is_sent_as_email(self):
        self.read_product()
        body = self.tool.body("POST", "auth/login")
        self.assertEqual(body, {"email": "swissref-shop", "password": "secret"})

    def test_an_expired_access_token_is_refreshed(self):
        self.read_product()
        self.tool.access = "expired"
        self.read_product()
        self.assertEqual((self.tool.logins, self.tool.refreshed), (1, 1))
        # The answer's empty refresh token does not replace the stored one.
        self.assertEqual(cycle_login.tokens(), ("access-2", "refresh-1"))

    def test_a_new_refresh_token_replaces_the_old_one(self):
        self.read_product()
        self.tool.access, self.tool.rotate = "expired", True
        self.read_product()
        self.assertEqual(cycle_login.tokens(), ("access-2", "refresh-2"))
        self.tool.access = "expired"
        self.read_product()
        self.assertEqual((self.tool.logins, self.tool.refreshed), (1, 2))

    def test_signs_in_again_when_the_refresh_is_rejected(self):
        self.read_product()
        self.tool.access = self.tool.refresh = "expired"
        self.read_product()
        self.assertEqual((self.tool.logins, self.tool.refreshed), (2, 0))

    def test_a_rejected_login_is_shown_and_not_repeated(self):
        self.tool.password = "changed"
        self.start()
        self.assertEqual(self.invoice().send_error, "login")
        self.assertEqual(self.retry().send_error, "login")
        self.assertEqual(self.tool.logins, 1)
        self.assertEqual(self.tool.invoices, {})

    def test_an_account_with_two_factor_login_is_rejected(self):
        self.tool.mfa = True
        self.start()
        self.assertEqual(self.invoice().send_error, "login")
        self.assertEqual(self.tool.invoices, {})


class VatTests(CycleInvoiceTestCase):
    def test_an_order_with_vat_is_not_passed_on(self):
        number, _lines = self.place(self.line(self.small))
        OrderLine.objects.update(vat_percent="8.10")
        self.act("start", number)
        self.assertEqual(self.tool.calls, [])
        self.assertEqual(self.invoice().send_error, "vat")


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

    def approve(self):
        self.client.force_authenticate(self.keeper)
        url = reverse("shop-invoices-send", args=[self.invoice().pk])
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url)

    def test_a_part_waits_for_approval_then_the_invoice_is_sent_anew(self):
        number, [line] = self.start()
        self.cancel(number, lines=[{"id": line, "quantity": 1}])
        [made] = self.tool.invoices.values()
        self.assertEqual(self.tool.count("POST", "reset-to-draft"), 0)
        self.approve()
        self.assertEqual(self.tool.count("POST", "reset-to-draft"), 1)
        self.assertEqual(made["items"][0]["quantity"], "1.00")
        invoice = self.invoice()
        self.assertEqual((invoice.step, str(invoice.amount)), ("sent", "40.00"))
        self.assertEqual(len(self.tool.mails), 2)

    def test_a_paid_invoice_is_not_reopened(self):
        number, [line] = self.start()
        [made] = self.tool.invoices.values()
        made["paid_sum"] = "80.00"
        self.cancel(number, lines=[{"id": line, "quantity": 1}])
        self.approve()
        self.assertEqual(self.tool.count("POST", "reset-to-draft"), 0)
        self.assertEqual(self.invoice().send_error, "paid")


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

    @override_settings(CYCLE_INVOICE_PASSWORD="")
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
        with (
            mock.patch("shop.cycle_login.tokens", return_value=("token", "")),
            mock.patch("shop.cycle_invoice.requests.request") as request,
        ):
            request.return_value = self.tool.answer(302)
            with self.assertRaises(cycle_invoice.Refused):
                cycle_invoice.request("GET", "api/x/")
        kwargs = request.call_args.kwargs
        self.assertEqual(kwargs["cookies"], {"auth-jwt": "token"})
        self.assertFalse(kwargs["allow_redirects"])

    def test_later_pages_go_to_the_configured_address(self):
        pages = [
            {"results": [1], "next": "https://elsewhere.example/api/x/?offset=1"},
            {"results": [2], "next": None},
        ]
        with (
            mock.patch("shop.cycle_login.tokens", return_value=("token", "")),
            mock.patch("shop.cycle_invoice.requests.request") as request,
        ):
            request.side_effect = [self.tool.answer(200, page) for page in pages]
            self.assertEqual(cycle_invoice.search("api/x/", {}), [1, 2])
        self.assertEqual(request.call_args.args[1], "http://invoice.test/api/x/")
