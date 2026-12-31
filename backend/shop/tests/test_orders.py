import uuid
from decimal import Decimal

from django.core import mail
from django.db import connection
from django.db.models import ProtectedError
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts import deletion
from audit.models import LogEntry
from ref_sys.tests.factories import member_of
from shop.models import Order
from shop.models import OrderLine
from shop.tests.test_catalogue import make_item
from shop.tests.test_stock import StockTestCase


class OrderTestCase(StockTestCase):
    def setUp(self):
        super().setUp()
        self.item.state = "available"
        self.item.price = Decimal("40.00")
        self.item.save()
        self.customer = member_of(
            "customer", "Shop logistics", email="customer@example.com"
        )
        self.other = member_of("other", "Shop logistics")

    def line(self, variant, quantity=1, **kwargs):
        return {
            "variant": variant.pk,
            "quantity": quantity,
            "price": str(variant.item.price),
            **kwargs,
        }

    def order(self, *lines, user=None, key=None, **kwargs):
        self.client.force_authenticate(user or self.customer)
        data = {"key": key or str(uuid.uuid4()), "lines": list(lines), **kwargs}
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("shop-orders"), data, format="json")
        self.client.force_authenticate(self.keeper)
        return response

    def cancel(self, order, *lines, user=None):
        self.client.force_authenticate(user or self.customer)
        data = {"lines": [{"id": pk, "quantity": q} for pk, q in lines]}
        url = reverse("shop-order-cancel", args=[order])
        response = self.client.post(url, data if lines else {}, format="json")
        self.client.force_authenticate(self.keeper)
        return response

    def held(self, variant):
        variant.refresh_from_db()
        return variant.reserved, variant.waiting


class PlaceOrderTests(OrderTestCase):
    def test_order_reserves_stock_and_is_confirmed(self):
        self.correct(self.small, 3)
        response = self.order(
            self.line(self.small, 2), self.line(self.medium), remark="Soon"
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "placed")
        self.assertEqual(response.data["total"], "120.00")
        self.assertEqual([x["reserved"] for x in response.data["lines"]], [2, 0])
        self.assertEqual(self.held(self.small), (2, 0))
        self.assertEqual(self.held(self.medium), (0, 1))
        [message] = mail.outbox
        self.assertEqual(message.to, ["customer@example.com"])
        self.assertIn("2 x Shirt (S), CHF 40.00", message.body)
        self.assertIn("CHF 120.00", message.body)
        # The line keeps what was ordered.
        self.item.price = Decimal("50.00")
        self.item.save()
        line = OrderLine.objects.first()
        self.assertEqual((line.price, line.name), (Decimal("40.00"), "Shirt"))

    def test_sent_twice_it_is_placed_once(self):
        key = str(uuid.uuid4())
        first = self.order(self.line(self.small), key=key)
        second = self.order(self.line(self.small), key=key)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_what_cannot_be_ordered(self):
        def refused(**kwargs):
            line = self.line(self.small) | kwargs
            response = self.order(line)
            self.assertEqual(response.status_code, 400, response.data)
            return str(response.data["lines"][0])

        self.assertIn("price", refused(price="39.00"))
        self.assertIn("cannot be personalised", refused(personalisation="Flo"))
        self.assertIn("no longer", refused(variant=0))
        self.item.personalised = self.item.made_to_order = True
        self.item.personalisation_max_length = 3
        self.item.save()
        self.assertIn("Enter the text", refused())
        self.assertIn("too long", refused(personalisation="Florian"))
        self.small.active = False
        self.small.save()
        self.assertIn("not available", refused(personalisation="Flo"))
        self.item.state = "hidden"
        self.item.save()
        self.assertIn("no longer", refused(personalisation="Flo"))
        self.assertFalse(Order.objects.exists())

    def test_made_to_order_keeps_no_stock(self):
        item = make_item("Badge holder", state="available", made_to_order=True)
        variant = item.variants.create()
        response = self.order(self.line(variant, 2))
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.held(variant), (0, 0))

    def test_only_those_who_may_order(self):
        outsider = member_of("outsider")
        response = self.order(self.line(self.small), user=outsider)
        self.assertEqual(response.status_code, 403)

    def test_each_sees_their_own_orders(self):
        self.order(self.line(self.small))
        number = self.order(self.line(self.small), user=self.other).data["id"]
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get(reverse("shop-orders")).data["count"], 1)
        self.assertEqual(self.cancel(number).status_code, 404)

    def test_queries_do_not_grow_with_the_lines(self):
        def variants(count):
            item = make_item(f"Item {count}", state="available")
            return [item.variants.create(size=str(n)) for n in range(count)]

        def queries(rows):
            with CaptureQueriesContext(connection) as context:
                response = self.order(*(self.line(v) for v in rows))
            self.assertEqual(response.status_code, 201, response.data)
            listing = len(context)
            with CaptureQueriesContext(connection) as context:
                self.cancel(response.data["id"])
            return listing, len(context)

        few, many = variants(2), variants(12)
        for variant in [*few, *many]:
            self.correct(variant, 1)
        queries(few)  # Loads the permissions of the user.
        self.assertEqual(queries(few), queries(many))


class ReservationTests(OrderTestCase):
    def test_stock_goes_to_the_oldest_order_first(self):
        self.correct(self.small, 1)
        first = self.order(self.line(self.small, 2)).data["id"]
        self.order(self.line(self.small, 2), user=self.other)
        self.assertEqual(self.held(self.small), (1, 3))
        self.deliver((self.small, 2))
        lines = OrderLine.objects.order_by("order_id")
        self.assertEqual([x.reserved for x in lines], [2, 1])
        # What the first order gives up goes to the second.
        self.cancel(first)
        self.assertEqual([x.reserved for x in lines.all()], [0, 2])
        self.assertEqual(self.held(self.small), (2, 0))

    def test_a_loss_takes_from_the_newest_order(self):
        self.correct(self.small, 3)
        self.order(self.line(self.small, 2))
        self.order(self.line(self.small, 1), user=self.other)
        self.assertEqual(self.correct(self.small, -2).status_code, 201)
        lines = OrderLine.objects.order_by("order_id")
        self.assertEqual([x.reserved for x in lines], [1, 0])
        self.assertEqual(self.held(self.small), (1, 2))

    def test_reserved_pieces_are_not_in_stock_for_others(self):
        self.correct(self.small, 1)
        self.order(self.line(self.small))
        item = self.client.get(reverse("shop-items")).data[0]
        self.assertEqual([v["in_stock"] for v in item["variants"]], [False, False])
        row = self.client.get(reverse("shop-stock")).data[0]
        self.assertEqual((row["reserved"], row["waiting"]), (1, 0))


class CancelTests(OrderTestCase):
    def setUp(self):
        super().setUp()
        self.correct(self.small, 5)
        response = self.order(self.line(self.small, 3), self.line(self.medium))
        self.number = response.data["id"]
        self.shirt, self.other_line = (x["id"] for x in response.data["lines"])

    def test_some_pieces_then_all(self):
        response = self.cancel(self.number, (self.shirt, 1))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "placed")
        self.assertEqual(response.data["total"], "120.00")
        self.assertEqual(self.held(self.small), (2, 0))
        response = self.cancel(self.number, (self.shirt, 2), (self.other_line, 1))
        self.assertEqual(response.data["status"], "cancelled")
        self.assertEqual(response.data["total"], "0.00")
        self.assertEqual(self.held(self.small), (0, 0))
        self.assertEqual(self.held(self.medium), (0, 0))

    def test_whole_order(self):
        response = self.cancel(self.number)
        self.assertEqual(response.data["status"], "cancelled")
        self.assertEqual(self.cancel(self.number).status_code, 400)

    def test_not_more_than_there_is_nor_once_in_progress(self):
        self.assertEqual(self.cancel(self.number, (self.shirt, 4)).status_code, 400)
        self.assertEqual(self.cancel(self.number, (0, 1)).status_code, 400)
        Order.objects.update(status=Order.Status.IN_PROGRESS)
        self.assertEqual(self.cancel(self.number).status_code, 400)
        self.assertEqual(self.held(self.small), (3, 0))

    def test_made_to_order_stays_while_there_are_orders(self):
        data = self.data(made_to_order=True)
        url = reverse("shop-item", args=[self.item.pk])
        self.correct(self.medium, 0)
        self.item.variants.update(on_hand=0)
        response = self.client.put(url, data, format="json")
        self.assertIn("made_to_order", response.data)


class AccountTests(OrderTestCase):
    def test_open_orders_block_deletion_and_anonymising_clears_texts(self):
        self.item.personalised = self.item.made_to_order = True
        self.item.save()
        response = self.order(
            self.line(self.small, personalisation="Flo"), remark="Call me"
        )
        number = response.data["id"]
        self.client.force_authenticate(self.customer)
        url = reverse("user-delete-own")
        data = {"confirm": "customer"}
        response = self.client.post(url, data, format="json")
        self.assertEqual(response.status_code, 409, response.data)
        self.cancel(number)
        deletion.delete_account(self.customer, notify=False)
        deletion.anonymise(self.customer)
        order = Order.objects.get()
        self.assertEqual((order.remark, order.lines.get().personalisation), ("", ""))
        self.assertFalse(LogEntry.objects.filter(target_type__model="orderline"))
        with self.assertRaises(ProtectedError):
            self.customer.delete()


class OrderPageTests(OrderTestCase):
    def test_own_orders_come_twenty_at_a_time_the_latest_first(self):
        numbers = [self.order(self.line(self.small)).data["id"] for _ in range(21)]
        self.client.force_authenticate(self.customer)

        def page(number):
            with CaptureQueriesContext(connection) as context:
                response = self.client.get(reverse("shop-orders"), {"page": number})
            return response.data, len(context)

        page(1)  # Loads the permissions of the user.
        first, full = page(1)
        second, single = page(2)
        self.assertEqual([x["id"] for x in first["results"]], numbers[:0:-1])
        self.assertEqual([x["id"] for x in second["results"]], numbers[:1])
        self.assertIsNone(second["next"])
        self.assertEqual(full, single)
