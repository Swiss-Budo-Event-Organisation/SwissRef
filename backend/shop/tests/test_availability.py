from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from shop.models import Item
from shop.tests.test_catalogue import make_item
from shop.tests.test_processing import ProcessingTestCase


class AvailabilityTests(ProcessingTestCase):
    def state(self):
        self.item.refresh_from_db()
        return self.item.state

    def set_state(self, state):
        Item.objects.filter(pk=self.item.pk).update(state=state)

    def test_follows_the_stock(self):
        self.correct(self.small, 1)
        self.assertEqual(self.state(), "available")
        number, _lines = self.place(self.line(self.small))
        self.assertEqual(self.state(), "out_of_stock")
        # It can still be ordered.
        self.assertEqual(self.order(self.line(self.medium)).status_code, 201)
        self.cancel(number)
        self.assertEqual(self.state(), "available")
        self.correct(self.small, -1)
        self.assertEqual(self.state(), "out_of_stock")
        self.deliver((self.small, 3))
        self.assertEqual(self.state(), "available")

    def test_a_delivery_ends_unavailable_but_not_hidden(self):
        self.set_state("unavailable")
        self.deliver((self.small, 1))
        self.assertEqual(self.state(), "available")
        self.set_state("hidden")
        self.deliver((self.small, 1))
        self.assertEqual(self.state(), "hidden")

    def test_a_correction_changes_it_only_when_asked(self):
        def correct(**extra):
            data = {"variant": self.small.pk, "quantity": 1, "reason": "Count"}
            url = reverse("shop-corrections")
            response = self.client.post(url, {**data, **extra}, format="json")
            self.assertEqual(response.status_code, 201, response.data)

        self.set_state("unavailable")
        correct()
        self.assertEqual(self.state(), "unavailable")
        correct(available=True)
        self.assertEqual(self.state(), "available")
        correct(available=False)
        self.assertEqual(self.state(), "unavailable")

    def test_not_set_by_hand_and_kept_on_editing(self):
        url = reverse("shop-item", args=[self.item.pk])
        data = self.client.get(reverse("shop-items")).data[0]
        data.pop("variants")
        response = self.client.put(
            url, {**data, "state": "out_of_stock"}, format="json"
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.set_state("out_of_stock")
        response = self.client.put(url, {**data, "state": "available"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.state(), "out_of_stock")

    def test_queries_do_not_grow_with_the_items(self):
        def queries(count):
            variants = []
            for number in range(count):
                item = make_item(f"Item {count} {number}", state="unavailable")
                variants.append(item.variants.create())
            with CaptureQueriesContext(connection) as context:
                response = self.deliver(*((v, 1) for v in variants))
            self.assertEqual(response.status_code, 201, response.data)
            return len(context)

        queries(1)  # Loads the permissions of the user.
        self.assertEqual(queries(2), queries(8))
