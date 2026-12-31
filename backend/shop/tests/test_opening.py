from django.contrib.auth.models import Group
from django.core import mail
from django.urls import reverse
from rest_framework.test import APITestCase

from push.models import Notification
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of
from shop.customers import GROUP
from shop.models import Category
from shop.tests.test_catalogue import make_item


class EveryoneMayOrderTests(APITestCase):
    def setUp(self):
        item = make_item("Tie", state="available")
        self.variant = item.variants.create()
        self.customer = make_user("customer")

    def order(self):
        line = {
            "variant": self.variant.pk,
            "quantity": 1,
            "price": str(self.variant.item.price),
        }
        data = {"key": "0a6f2c1e-1111-4222-8333-444455556666", "lines": [line]}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("shop-orders"), data, format="json")

    def test_a_new_account_may_browse_and_order(self):
        self.client.force_authenticate(self.customer)
        for name in ("shop-items", "shop-categories", "shop-orders"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        response = self.order()
        self.assertEqual(response.status_code, 201, response.data)

    def test_but_not_keep_or_process(self):
        self.client.force_authenticate(self.customer)
        Category.objects.create(name="Other")
        for name in ("shop-stock", "shop-invoices", "shop-deliveries"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        for name in ("shop-items", "shop-categories"):
            response = self.client.post(reverse(name), {}, format="json")
            self.assertEqual(response.status_code, 403, name)

    def test_without_the_group_no_ordering(self):
        self.customer.groups.remove(Group.objects.get(name=GROUP))
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.order().status_code, 403)

    def test_those_who_process_are_told_of_an_order_if_they_chose_it(self):
        keeper = member_of("keeper", "Shop logistics")
        keeper.email = "keeper@example.com"
        keeper.save()
        kind = Notification.objects.get(key="shop_orders", channel="email")
        kind.subscribers.add(keeper, make_user("curious"))
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.order().status_code, 201)
        told = [message for message in mail.outbox if message.to == [keeper.email]]
        self.assertEqual([message.subject for message in told], ["New shop order"])
        self.assertNotIn("curious@example.com", [m.to[0] for m in mail.outbox])
