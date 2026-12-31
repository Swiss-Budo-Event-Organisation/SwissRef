import datetime
import io

from django.db import connection
from django.test import SimpleTestCase
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from competition.models import Event
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import member_of
from shop import letterhead
from shop import operator
from shop.models import Order
from shop.tests.test_processing import ProcessingTestCase


class CollectionTestCase(ProcessingTestCase):
    def setUp(self):
        super().setUp()
        later = timezone.now() + datetime.timedelta(days=30)
        self.event = make_event(name="Cup <Bern>", start=later)
        self.mark(self.event)

    def mark(self, event, **data):
        url = reverse("shop-collection", args=[event.pk])
        response = self.client.put(url, {"order_until": None, **data}, format="json")
        self.assertEqual(response.status_code, 200, response.data)

    def choose(self, order, event, name="shop-order-event", user=None):
        self.client.force_authenticate(user or self.customer)
        url = reverse(name, args=[order])
        response = self.client.post(url, {"event": event}, format="json")
        self.client.force_authenticate(self.keeper)
        return response

    def listed(self, user=None):
        self.client.force_authenticate(user or self.customer)
        response = self.client.get(reverse("shop-collection-events"))
        self.client.force_authenticate(self.keeper)
        return [row["id"] for row in response.data]


class CollectionTests(CollectionTestCase):
    def test_mark_choose_and_unmark(self):
        url = reverse("shop-collection", args=[self.event.pk])
        self.assertEqual(self.client.get(url).data, {"point": {"order_until": None}})
        self.assertEqual(self.listed(), [self.event.pk])
        number, _lines = self.place(self.line(self.small), event=self.event.pk)
        order = self.client.get(reverse("shop-manage-orders")).data[0]
        self.assertTrue(order["event"]["available"])
        self.assertEqual(self.choose(number, None).data["event"], None)
        response = self.choose(number, self.event.pk)
        self.assertEqual(response.data["event"]["name"], "Cup <Bern>")

        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).data, {"point": None})
        row = self.client.get(reverse("shop-manage-orders")).data[0]
        self.assertFalse(row["event"]["available"])
        self.assertEqual(self.choose(number, self.event.pk).status_code, 400)

    def test_past_late_and_hidden_events_cannot_be_chosen(self):
        past = make_event(name="Old", start=timezone.now() - datetime.timedelta(2))
        self.mark(past)
        yesterday = timezone.localdate() - datetime.timedelta(1)
        self.mark(self.event, order_until=yesterday.isoformat())
        self.assertEqual(self.listed(), [])
        response = self.order(self.line(self.small), event=self.event.pk)
        self.assertIn("event", response.data)
        self.mark(self.event)
        Event.objects.filter(pk=self.event.pk).update(status=Event.Status.HIDDEN)
        self.assertEqual(self.listed(), [])
        everything = self.client.get(reverse("shop-collection-events") + "?all=1")
        self.assertEqual(len(everything.data), 2)

    def test_user_moves_it_only_while_placed_the_shop_until_completed(self):
        number, _lines = self.place(self.line(self.small))
        self.act("start", number)
        self.assertEqual(self.choose(number, self.event.pk).status_code, 400)
        response = self.choose(
            number, self.event.pk, "shop-order-shop-event", self.keeper
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(Order.objects.get().event, self.event)

    def test_only_those_who_may(self):
        outsider = member_of("outsider")
        self.client.force_authenticate(outsider)
        collection = reverse("shop-collection", args=[self.event.pk])
        packing = reverse("shop-packing-list", args=[self.event.pk])
        self.assertEqual(self.client.get(collection).status_code, 403)
        response = self.client.put(collection, {}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.delete(collection).status_code, 403)
        self.assertEqual(self.client.get(packing).status_code, 403)

    def test_packing_list(self):
        self.correct(self.small, 3)
        self.place(self.line(self.small, 2), event=self.event.pk)
        self.place(
            self.line(self.small, 2),
            self.line(self.medium),
            event=self.event.pk,
            user=self.other,
        )
        url = reverse("shop-packing-list", args=[self.event.pk])
        pdf = self.client.get(url)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        book = load_workbook(io.BytesIO(self.client.get(url + "?as=xlsx").content))
        totals, orders = (
            [[cell.value for cell in row] for row in sheet.rows] for sheet in book
        )
        self.assertEqual(totals[1:], [["Shirt", "S", 3]])
        self.assertEqual(
            [[row[0], *row[2:4], *row[5:]] for row in orders[1:]],
            [
                ["customer", "Shirt", "S", 2, 0],
                ["other", "Shirt", "S", 1, 1],
                ["other", "Shirt", "M", 0, 1],
            ],
        )

    def test_queries_do_not_grow_with_the_orders(self):
        def count(url):
            with CaptureQueriesContext(connection) as context:
                self.assertEqual(self.client.get(url).status_code, 200)
            return len(context)

        self.correct(self.small, 50)
        urls = [
            reverse("shop-manage-orders"),
            reverse("shop-packing-list", args=[self.event.pk]),
            reverse("shop-collection-events"),
        ]
        self.place(self.line(self.small), event=self.event.pk)
        count(urls[0])  # Loads the permissions of the user.
        few = [count(url) for url in urls]
        for number in range(4):
            event = make_event(name=f"E{number}", start=self.event.start)
            self.mark(event)
            self.place(self.line(self.small), event=event.pk)
            self.place(self.line(self.small), event=self.event.pk)
        self.client.force_authenticate(self.keeper)
        self.assertEqual([count(url) for url in urls], few)


class FooterTests(SimpleTestCase):
    MAIN = {
        "ORGANISATION_NAME": "Example Association",
        "ORGANISATION_ADDRESS": "Example Street 1\n3000 Bern",
        "ORGANISATION_EMAIL": "office@example.org",
    }
    NO_SHOP = {f"SHOP_ORGANISATION_{field.upper()}": "" for field in operator.FIELDS}

    @override_settings(**MAIN, **NO_SHOP)
    def test_footer_has_the_operator_without_shop_details(self):
        self.assertEqual(
            letterhead.footer_parts(),
            [
                "Example Association, Example Street 1, 3000 Bern",
                "office@example.org",
            ],
        )

    @override_settings(
        **MAIN,
        **NO_SHOP
        | {
            "SHOP_ORGANISATION_NAME": "Example Shop",
            "SHOP_ORGANISATION_WEBSITE": "shop.example.org",
        },
    )
    def test_footer_never_mixes_the_shop_and_the_operator(self):
        self.assertEqual(
            letterhead.footer_parts(), ["Example Shop", "shop.example.org"]
        )
