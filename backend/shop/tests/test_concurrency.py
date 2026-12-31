"""
Two requests at the same moment (PostgreSQL only). The first one runs and does
not commit yet; the second one, in its own connection, has to wait for it and
then see what it changed.
"""

import uuid
from threading import Thread

from django.contrib.contenttypes.models import ContentType
from django.db import connections
from django.db import transaction
from django.test import TransactionTestCase
from django.test import skipUnlessDBFeature
from rest_framework.exceptions import ValidationError

from ref_sys.tests.factories import make_user
from shop import invoicing
from shop import orders
from shop.models import Invoice
from shop.models import Order
from shop.tests.test_catalogue import make_item


@skipUnlessDBFeature("has_select_for_update")
class ConcurrencyTests(TransactionTestCase):
    # Keeps the data the migrations create (VAT rates), here and for later tests.
    serialized_rollback = True

    def setUp(self):
        # Ids cached by earlier tests are gone once the tables were emptied.
        ContentType.objects.clear_cache()
        self.item = make_item("Shirt", state="available")
        self.variant = self.item.variants.create(size="S", on_hand=1)
        self.anna = make_user("anna")
        self.ben = make_user("ben")

    def place(self, user, key=None, quantity=1):
        row = {
            "variant": self.variant.pk,
            "quantity": quantity,
            "price": self.item.price,
            "personalisation": "",
        }
        return orders.place_order(user, key or uuid.uuid4(), "", [row])

    def meanwhile(self, first, second):
        """Run `second` while `first` is not committed yet.

        Returns:
            What `second` returned or the ValidationError it raised.
        """
        outcome = []

        def run():
            try:
                outcome.append(second())
            except Exception as error:
                outcome.append(error)
            finally:
                connections.close_all()

        thread = Thread(target=run)
        with transaction.atomic():
            first()
            thread.start()
            thread.join(1)
            self.assertTrue(thread.is_alive(), "The second request did not wait.")
        thread.join(10)
        self.assertFalse(thread.is_alive())
        [result] = outcome
        if isinstance(result, Exception) and not isinstance(result, ValidationError):
            raise result
        return result

    def test_two_buyers_of_the_last_piece(self):
        self.meanwhile(lambda: self.place(self.anna), lambda: self.place(self.ben))
        self.variant.refresh_from_db()
        self.assertEqual((self.variant.reserved, self.variant.waiting), (1, 1))
        held = Order.objects.order_by("pk").values_list("user", "lines__reserved")
        self.assertEqual(list(held), [(self.anna.pk, 1), (self.ben.pk, 0)])

    def test_the_same_order_sent_twice_at_once(self):
        key = uuid.uuid4()
        order, created = self.meanwhile(
            lambda: self.place(self.anna, key), lambda: self.place(self.anna, key)
        )
        self.assertFalse(created)
        self.assertEqual(Order.objects.get().pk, order.pk)

    def test_cancelling_while_handed_over(self):
        order, _created = self.place(self.anna)
        orders.start(order)
        result = self.meanwhile(
            lambda: orders.hand_over(order),
            lambda: orders.cancel(order, reason="Gone"),
        )
        self.assertIsInstance(result, ValidationError)
        line = order.lines.get()
        self.assertEqual((line.handed_over, line.cancelled, line.reserved), (1, 0, 0))
        self.variant.refresh_from_db()
        self.assertEqual((self.variant.on_hand, self.variant.reserved), (0, 0))

    def test_marking_invoiced_while_cancelled(self):
        order, _created = self.place(self.anna, quantity=2)
        orders.start(order)
        invoice = invoicing.invoices(False).get()
        seen = [{"id": invoice.pk, "total": invoice.total}]
        line = order.lines.get()
        result = self.meanwhile(
            lambda: orders.cancel(order, {line.pk: 1}, reason="Gone"),
            lambda: invoicing.mark_invoiced(seen),
        )
        self.assertIsInstance(result, ValidationError)
        self.assertEqual(Invoice.objects.get().amount, 0)
