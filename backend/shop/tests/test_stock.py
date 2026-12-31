import datetime

from django.db import connection
from django.db.models import ProtectedError
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from audit.models import LogEntry
from ref_sys.tests.factories import make_user
from shop.models import Delivery
from shop.models import StockCorrection
from shop.tests.test_api import CatalogueAPITestCase
from shop.tests.test_api import make_viewer
from shop.tests.test_catalogue import make_item

LATER = datetime.date(2027, 2, 1)


class StockTestCase(CatalogueAPITestCase):
    def setUp(self):
        super().setUp()
        self.item = make_item("Shirt")
        self.small = self.item.variants.create(size="S", expected_on=LATER)
        self.medium = self.item.variants.create(size="M", position=1)

    def deliver(self, *lines, **kwargs):
        data = {
            "received_on": "2026-12-31",
            "lines": [{"variant": v.pk, "quantity": q} for v, q in lines],
            **kwargs,
        }
        return self.client.post(reverse("shop-deliveries"), data, format="json")

    def correct(self, variant, quantity, reason="Count"):
        data = {"variant": variant.pk, "quantity": quantity, "reason": reason}
        return self.client.post(reverse("shop-corrections"), data, format="json")

    def amounts(self):
        self.small.refresh_from_db()
        self.medium.refresh_from_db()
        return self.small.on_hand, self.medium.on_hand


class DeliveryTests(StockTestCase):
    def test_delivery_adds_to_the_stock(self):
        response = self.deliver((self.small, 5), (self.medium, 2), note="Box 1")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.amounts(), (5, 2))
        # What arrived is no longer expected.
        self.assertIsNone(self.small.expected_on)
        delivery = Delivery.objects.get()
        self.assertEqual(delivery.booked_by, self.keeper)
        self.assertEqual(len(response.data["lines"]), 2)
        self.deliver((self.small, 1))
        self.assertEqual(self.amounts(), (6, 2))
        log = LogEntry.objects.filter(
            target_type__model="variant", target_id=self.small.pk, action="updated"
        )
        self.assertEqual(log.count(), 2)
        listed = self.client.get(reverse("shop-deliveries")).data
        self.assertEqual([d["note"] for d in listed], ["", "Box 1"])

    def test_refused_lines(self):
        made = make_item("Badge", made_to_order=True).variants.create()
        for lines in ([(self.small, 1), (self.small, 2)], [(made, 1)], []):
            with self.subTest(lines=lines):
                response = self.deliver(*lines)
                self.assertEqual(response.status_code, 400)
                self.assertIn("lines", response.data)
        self.assertEqual(self.deliver((self.small, 0)).status_code, 400)
        self.assertFalse(Delivery.objects.exists())

    def test_queries_do_not_grow_with_lines(self):
        def count(number):
            variants = [
                make_item(f"Item {number}-{i}").variants.create(size="S")
                for i in range(number)
            ]
            with CaptureQueriesContext(connection) as queries:
                response = self.deliver(*[(v, 1) for v in variants])
            self.assertEqual(response.status_code, 201, response.data)
            return len(queries)

        count(1)  # loads the permissions of the user
        self.assertEqual(count(10), count(2))


class CorrectionTests(StockTestCase):
    def test_add_and_take_away(self):
        self.assertEqual(self.correct(self.small, 4).status_code, 201)
        self.assertEqual(self.correct(self.small, -1).status_code, 201)
        self.assertEqual(self.amounts(), (3, 0))
        # A correction is no delivery, so the date stays.
        self.assertEqual(self.small.expected_on, LATER)
        self.assertEqual(StockCorrection.objects.first().booked_by, self.keeper)
        self.assertEqual(len(self.client.get(reverse("shop-corrections")).data), 2)

    def test_refused(self):
        for quantity, reason in ((0, "Count"), (-1, "Lost"), (1, "")):
            with self.subTest(quantity=quantity, reason=reason):
                response = self.correct(self.small, quantity, reason)
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.amounts(), (0, 0))
        self.assertFalse(StockCorrection.objects.exists())


class StockListTests(StockTestCase):
    def test_stocked_sizes(self):
        make_item("Badge", made_to_order=True).variants.create()
        response = self.client.get(reverse("shop-stock"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [(row["name"], row["size"], row["on_hand"]) for row in response.data],
            [("Shirt", "S", 0), ("Shirt", "M", 0)],
        )

    def test_set_minimum_and_date(self):
        url = reverse("shop-stock-size", args=[self.medium.pk])
        data = {"minimum": 3, "expected_on": "2027-03-01", "on_hand": 99}
        response = self.client.patch(url, data, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.medium.refresh_from_db()
        self.assertEqual(self.medium.minimum, 3)
        self.assertEqual(self.medium.expected_on, datetime.date(2027, 3, 1))
        # The amount only changes by bookings.
        self.assertEqual(self.medium.on_hand, 0)

    def test_queries_do_not_grow_with_sizes(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.client.get(reverse("shop-stock"))
            return len(queries)

        count()  # loads the permissions of the user
        few = count()
        for number in range(10):
            make_item(f"Item {number}").variants.create(size="S")
        self.assertEqual(count(), few)

    def test_only_for_those_who_book(self):
        self.client.force_authenticate(make_viewer())
        for name in ("shop-stock", "shop-deliveries", "shop-corrections"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        url = reverse("shop-stock-size", args=[self.small.pk])
        self.assertEqual(self.client.patch(url, {"minimum": 1}).status_code, 403)
        self.assertEqual(self.deliver((self.small, 1)).status_code, 403)
        self.assertEqual(self.correct(self.small, 1).status_code, 403)


class BookedItemTests(StockTestCase):
    """What has bookings keeps them."""

    def setUp(self):
        super().setUp()
        self.deliver((self.small, 2))

    def test_shop_shows_what_is_in_stock(self):
        item = self.client.get(reverse("shop-items")).data[0]
        self.assertEqual(
            [(v["size"], v["in_stock"]) for v in item["variants"]],
            [("S", True), ("M", False)],
        )
        self.assertNotIn("on_hand", item["variants"][0])

    def test_item_and_size_stay(self):
        url = reverse("shop-item", args=[self.item.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 400)
        data = self.data(variants=[{"id": self.medium.pk, "size": "M"}])
        response = self.client.put(url, data, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("variants", response.data)
        self.assertEqual(self.item.variants.count(), 2)
        with self.assertRaises(ProtectedError):
            self.small.delete()

    def test_not_made_to_order_with_stock(self):
        url = reverse("shop-item", args=[self.item.pk])
        data = self.data(made_to_order=True)
        response = self.client.put(url, data, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("made_to_order", response.data)


class BulkSettingsTests(StockTestCase):
    def change(self, variants, **data):
        url = reverse("shop-stock-bulk")
        data["variants"] = [variant.pk for variant in variants]
        return self.client.post(url, data, format="json")

    def test_sets_only_what_is_sent_on_all(self):
        response = self.change([self.small, self.medium], minimum=4)
        self.assertEqual(response.status_code, 204, response.data)
        self.small.refresh_from_db()
        self.assertEqual((self.small.minimum, self.small.expected_on), (4, LATER))
        self.change([self.small, self.medium], expected_on=None)
        self.small.refresh_from_db()
        self.assertEqual((self.small.minimum, self.small.expected_on), (4, None))

    def test_all_or_nothing(self):
        made = make_item("Badge", made_to_order=True).variants.create()
        response = self.change([self.small, made], minimum=4)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.change([self.small]).status_code, 400)
        self.small.refresh_from_db()
        self.assertEqual(self.small.minimum, 0)
        self.client.force_authenticate(make_user("nobody"))
        self.assertEqual(self.change([self.small], minimum=1).status_code, 403)

    def test_queries_do_not_grow_with_the_sizes(self):
        def queries(count):
            rows = [
                self.item.variants.create(size=f"{count}-{n}") for n in range(count)
            ]
            with CaptureQueriesContext(connection) as context:
                response = self.change(rows, minimum=2)
            self.assertEqual(response.status_code, 204, response.data)
            return len(context)

        queries(1)  # Loads the permissions of the user.
        self.assertEqual(queries(2), queries(12))
