from django.contrib.auth.models import Permission
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APITestCase

from audit.models import LogEntry
from ref_sys.tests.factories import make_user
from ref_sys.tests.factories import member_of
from shop.models import Category
from shop.models import Item
from shop.models import Variant
from shop.models import VatRate
from shop.tests.test_catalogue import make_item


def make_viewer():
    """A user who may browse the shop but not keep it."""
    user = make_user("viewer")
    for codename in ("view_item", "view_category"):
        user.user_permissions.add(
            Permission.objects.get(content_type__app_label="shop", codename=codename)
        )
    return user


class CatalogueAPITestCase(APITestCase):
    def setUp(self):
        self.keeper = member_of("logistics", "Shop logistics")
        self.client.force_authenticate(self.keeper)
        self.category = Category.objects.create(name="Clothing")

    def data(self, **kwargs):
        return {
            "category": self.category.pk,
            "name": "Shirt",
            "description": "A shirt.",
            "price": "40.00",
            **kwargs,
        }

    def sizes(self, item):
        return list(item.variants.order_by("position").values_list("size", flat=True))


class ItemListTests(CatalogueAPITestCase):
    def setUp(self):
        super().setUp()
        self.shown = make_item("Tie")
        self.hidden = make_item("Socks")
        self.shown.state = Item.State.UNAVAILABLE
        self.shown.save()

    def names(self):
        response = self.client.get(reverse("shop-items"))
        self.assertEqual(response.status_code, 200)
        return [item["name"] for item in response.data]

    def test_keepers_see_hidden_items(self):
        self.assertEqual(self.names(), ["Socks", "Tie"])

    def test_others_do_not_see_hidden_items(self):
        self.client.force_authenticate(make_viewer())
        self.assertEqual(self.names(), ["Tie"])

    def test_nothing_without_permission(self):
        self.client.force_authenticate(member_of("someone"))
        for name in ("shop-items", "shop-categories", "shop-vat-rates"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_viewers_change_nothing(self):
        self.client.force_authenticate(make_viewer())
        url = reverse("shop-item", args=[self.shown.pk])
        self.assertEqual(self.client.put(url, self.data()).status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        response = self.client.post(reverse("shop-items"), self.data())
        self.assertEqual(response.status_code, 403)

    def test_queries_do_not_grow_with_items(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.client.get(reverse("shop-items"))
            return len(queries)

        for item in (self.shown, self.hidden):
            Variant.objects.create(item=item, size="M")
        count()  # loads the permissions of the user
        few = count()
        for number in range(10):
            Variant.objects.create(item=make_item(f"Item {number}"), size="M")
        self.assertEqual(count(), few)


class ItemWriteTests(CatalogueAPITestCase):
    def post(self, **kwargs):
        return self.client.post(
            reverse("shop-items"), self.data(**kwargs), format="json"
        )

    def put(self, item, **kwargs):
        url = reverse("shop-item", args=[item.pk])
        return self.client.put(url, self.data(**kwargs), format="json")

    def shirt(self, *sizes):
        response = self.post(variants=[{"size": size} for size in sizes])
        self.assertEqual(response.status_code, 201, response.data)
        return Item.objects.get(pk=response.data["id"])

    def test_item_without_sizes_gets_one_variant(self):
        response = self.post()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual([v["size"] for v in response.data["variants"]], [""])
        self.assertEqual(response.data["state"], "hidden")

    def test_sizes_keep_their_order(self):
        self.assertEqual(self.sizes(self.shirt("S", "M", "L")), ["S", "M", "L"])

    def test_change_sizes(self):
        item = self.shirt("S", "M", "L")
        ids = {v.size: v.pk for v in item.variants.all()}
        response = self.put(
            item,
            variants=[
                {"id": ids["L"], "size": "L", "active": False},
                {"id": ids["M"], "size": "Medium"},
                {"size": "S"},
            ],
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            [(v["size"], v["active"]) for v in response.data["variants"]],
            [("L", False), ("Medium", True), ("S", True)],
        )
        self.assertFalse(Variant.objects.filter(pk=ids["S"]).exists())
        self.assertEqual(Variant.objects.get(pk=ids["M"]).size, "Medium")
        actions = LogEntry.objects.filter(
            target_type__model="variant", target_id=ids["S"]
        ).values_list("action", flat=True)
        self.assertCountEqual(actions, ["created", "deleted"])

    def test_sizes_are_kept_when_not_sent(self):
        item = self.shirt("S", "M")
        self.assertEqual(self.put(item).status_code, 200)
        self.assertEqual(self.sizes(item), ["S", "M"])

    def test_no_sizes_leaves_one_variant(self):
        item = self.shirt("S", "M")
        self.assertEqual(self.put(item, variants=[]).status_code, 200)
        self.assertEqual(self.sizes(item), [""])
        variant = item.variants.get()
        self.assertEqual(self.put(item, variants=[]).status_code, 200)
        self.assertEqual(item.variants.get(), variant)

    def test_refused_sizes(self):
        item = self.shirt("S", "M")
        small, medium = item.variants.order_by("position")
        other = make_item().variants.create(size="S")
        for rows in (
            [{"size": "S"}, {"size": "S"}],
            [{"size": "S"}, {}],
            [{"id": other.pk, "size": "S"}],
            [{"id": small.pk, "size": "M"}, {"id": medium.pk, "size": "S"}],
        ):
            with self.subTest(rows=rows):
                response = self.put(item, variants=rows)
                self.assertEqual(response.status_code, 400)
                self.assertIn("variants", response.data)
        self.assertEqual(self.sizes(item), ["S", "M"])

    def test_queries_do_not_grow_with_sizes(self):
        def count(sizes):
            item = self.shirt(*sizes)
            rows = [
                {"id": v.pk, "size": f"{v.size}x"}
                for v in item.variants.order_by("position")[1:]
            ]
            with CaptureQueriesContext(connection) as queries:
                response = self.put(item, variants=[*rows, {"size": "new"}])
            self.assertEqual(response.status_code, 200, response.data)
            return len(queries)

        few = count(["a", "b", "c"])
        self.assertEqual(count([f"s{number}" for number in range(12)]), few)

    def test_personalised_item_is_made_to_order(self):
        response = self.post(personalised=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("made_to_order", response.data)
        response = self.post(personalised=True, made_to_order=True)
        self.assertEqual(response.status_code, 201, response.data)

    def test_no_vat_rate(self):
        VatRate.objects.all().delete()
        response = self.post()
        self.assertEqual(response.status_code, 400)
        self.assertIn("vat_rate", response.data)

    def test_delete(self):
        item = self.shirt("S")
        response = self.client.delete(reverse("shop-item", args=[item.pk]))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Variant.objects.exists())


class CategoryAPITests(CatalogueAPITestCase):
    def put(self, category, **data):
        url = reverse("shop-category", args=[category.pk])
        return self.client.put(url, {"name": category.name, **data}, format="json")

    def test_create_and_move(self):
        response = self.client.post(
            reverse("shop-categories"),
            {"name": "Shirts", "name_de": "Hemden", "parent": self.category.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        shirts = Category.objects.get(pk=response.data["id"])
        self.assertEqual(shirts.parent, self.category)
        self.assertEqual(self.put(shirts, parent=None).status_code, 200)

    def test_no_circle(self):
        shirts = Category.objects.create(name="Shirts", parent=self.category)
        for parent in (self.category, shirts):
            with self.subTest(parent=parent):
                response = self.put(self.category, parent=parent.pk)
                self.assertEqual(response.status_code, 400)
                self.assertIn("parent", response.data)

    def test_delete(self):
        shirts = Category.objects.create(name="Shirts", parent=self.category)
        url = reverse("shop-category", args=[self.category.pk])
        self.assertEqual(self.client.delete(url).status_code, 204)
        shirts.refresh_from_db()
        self.assertIsNone(shirts.parent)

    def test_category_with_items_stays(self):
        make_item()
        url = reverse("shop-category", args=[self.category.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)


class VatRateAPITests(CatalogueAPITestCase):
    def test_list(self):
        response = self.client.get(reverse("shop-vat-rates"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [rate["name"] for rate in response.data],
            ["No VAT", "Reduced rate", "Accommodation", "Normal rate"],
        )


class ItemPageTests(APITestCase):
    def test_the_shop_gets_twenty_items_at_a_time_without_hidden_ones(self):
        self.client.force_authenticate(member_of("keeper", "Shop logistics"))
        for number in range(22):
            make_item(f"Item {number:02}", state="available").variants.create()
        make_item("Item 00 secret", state="hidden").variants.create()

        def page(number):
            with CaptureQueriesContext(connection) as context:
                response = self.client.get(reverse("shop-items"), {"page": number})
            return response.data, len(context)

        page(1)  # Loads the permissions of the user.
        first, full = page(1)
        second, rest = page(2)
        names = [item["name"] for item in first["results"] + second["results"]]
        self.assertEqual(names, [f"Item {number:02}" for number in range(22)])
        self.assertIsNone(second["next"])
        self.assertEqual(full, rest)
        self.assertEqual(len(self.client.get(reverse("shop-items")).data), 23)


class ItemVatTests(APITestCase):
    def test_says_which_prices_include_vat(self):
        self.client.force_authenticate(member_of("keeper", "Shop logistics"))
        free = VatRate.objects.get(rate=0)
        make_item("Socks", state="available", vat_rate=free).variants.create()
        make_item("Tie", state="available").variants.create()
        response = self.client.get(reverse("shop-items"), {"page": 1})
        self.assertEqual(
            [(item["name"], item["with_vat"]) for item in response.data["results"]],
            [("Socks", False), ("Tie", True)],
        )
