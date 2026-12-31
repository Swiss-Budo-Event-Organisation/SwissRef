from django.core import mail
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from ref_sys.tests.factories import member_of
from shop.models import Order
from shop.models import OrderLine
from shop.tests.test_catalogue import make_item
from shop.tests.test_orders import OrderTestCase


class ProcessingTestCase(OrderTestCase):
    def act(self, name, order, data=None):
        with self.captureOnCommitCallbacks(execute=True):
            url = reverse(f"shop-order-{name}", args=[order])
            return self.client.post(url, data or {}, format="json")

    def place(self, *lines, **kwargs):
        response = self.order(*lines, **kwargs)
        self.assertEqual(response.status_code, 201, response.data)
        mail.outbox.clear()
        ids = [line["id"] for line in response.data["lines"]]
        return response.data["id"], ids


class ProcessingTests(ProcessingTestCase):
    def test_start_hand_over_and_complete(self):
        self.correct(self.small, 1)
        number, [line] = self.place(self.line(self.small, 3))
        response = self.act("start", number)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "in_progress")
        self.assertEqual(response.data["user_name"], "customer")
        self.assertEqual(mail.outbox, [])
        self.assertEqual(self.act("start", number).status_code, 400)
        self.assertEqual(self.cancel(number).status_code, 400)

        response = self.act("handover", number)
        self.assertEqual(response.data["lines"][0]["handed_over"], 1)
        self.small.refresh_from_db()
        self.assertEqual((self.small.on_hand, self.held(self.small)), (0, (0, 2)))
        self.assertEqual(self.act("handover", number).status_code, 400)

        # The rest arrives: the user is told once that it is ready.
        with self.captureOnCommitCallbacks(execute=True):
            self.deliver((self.small, 2))
        [message] = mail.outbox
        self.assertIn("2 x Shirt (S)", message.body)
        too_much = {"lines": [{"id": line, "quantity": 3}]}
        self.assertEqual(self.act("handover", number, too_much).status_code, 400)
        response = self.act("handover", number)
        self.assertEqual(response.data["status"], "completed")
        self.assertEqual(len(mail.outbox), 1)

    def test_ready_at_start(self):
        self.correct(self.small, 1)
        number, _lines = self.place(self.line(self.small))
        self.act("start", number)
        [message] = mail.outbox
        self.assertIn("ready", message.subject)

    def test_shop_cancels_with_a_reason(self):
        self.correct(self.small, 3)
        number, [shirt, other] = self.place(
            self.line(self.small, 2), self.line(self.medium)
        )
        self.assertEqual(self.act("shop-cancel", number).status_code, 400)
        data = {"reason": "Sold out", "lines": [{"id": other, "quantity": 1}]}
        response = self.act("shop-cancel", number, data)
        self.assertEqual(response.data["cancel_reason"], "Sold out")
        [message] = mail.outbox
        self.assertIn("1 x Shirt (M)", message.body)
        self.assertIn("Sold out", message.body)
        self.act("start", number)
        self.act("handover", number, {"lines": [{"id": shirt, "quantity": 1}]})
        response = self.act("shop-cancel", number, {"reason": "Lost"})
        self.assertEqual(response.data["status"], "completed")
        self.assertEqual(self.held(self.small), (0, 0))
        closed = self.client.get(reverse("shop-manage-orders") + "?status=completed")
        self.assertEqual([o["id"] for o in closed.data], [number])
        self.assertEqual(self.client.get(reverse("shop-manage-orders")).data, [])

    def test_only_those_who_process(self):
        number, _lines = self.place(self.line(self.small))
        outsider = member_of("outsider")
        self.client.force_authenticate(outsider)
        urls = [reverse("shop-manage-orders"), reverse("shop-made-to-order")]
        for url in [*urls, reverse("shop-made-to-order-csv")]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        for name in ("start", "handover", "shop-cancel"):
            self.assertEqual(self.act(name, number).status_code, 403, name)

    def test_queries_do_not_grow_with_the_orders_and_lines(self):
        def variants(count):
            item = make_item(f"Item {count}", state="available")
            rows = [item.variants.create(size=str(n)) for n in range(count)]
            for variant in rows:
                self.correct(variant, 5)
            return rows

        def queries(rows):
            number, _lines = self.place(*(self.line(v) for v in rows))
            counts = []
            for name in ("start", "handover"):
                with CaptureQueriesContext(connection) as context:
                    response = self.act(name, number)
                self.assertEqual(response.status_code, 200, response.data)
                counts.append(len(context))
            return counts

        few, many = variants(2), variants(12)
        queries(few)  # Loads the permissions of the user.
        self.assertEqual(queries(few), queries(many))

        def listing():
            with CaptureQueriesContext(connection) as context:
                self.client.get(reverse("shop-manage-orders"))
            return len(context)

        self.place(self.line(few[0]))
        one = listing()
        for variant in many:
            self.place(self.line(variant))
        self.assertEqual(listing(), one)


class MadeToOrderTests(ProcessingTestCase):
    def setUp(self):
        super().setUp()
        self.item.personalised = self.item.made_to_order = True
        self.item.save()
        self.number, [self.first, self.second] = self.place(
            self.line(self.small, 2, personalisation="=Flo"),
            self.line(self.medium, personalisation="Ann"),
        )

    def arrive(self, line, quantity):
        data = {
            "received_on": "2026-12-31",
            "lines": [{"order_line": line, "quantity": quantity}],
        }
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("shop-deliveries"), data, format="json")

    def test_goods_arrive_for_their_order_line(self):
        waiting = self.client.get(reverse("shop-made-to-order")).data
        self.assertEqual([x["waiting"] for x in waiting], [1, 2])
        export = self.client.get(reverse("shop-made-to-order-csv"))
        text = export.content.decode("utf-8-sig")
        self.assertIn(f"Shirt,S,'=Flo,2,{self.number}", text)
        self.act("start", self.number)
        self.assertEqual(self.arrive(self.first, 3).status_code, 400)
        response = self.arrive(self.first, 2)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(mail.outbox, [])
        self.arrive(self.second, 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.client.get(reverse("shop-made-to-order")).data, [])
        self.assertEqual(
            list(OrderLine.objects.values_list("reserved", flat=True)), [2, 1]
        )
        response = self.act("handover", self.number)
        self.assertEqual(response.data["status"], "completed")
        self.assertEqual(Order.objects.get().status, "completed")
        self.assertEqual(self.amounts(), (0, 0))
