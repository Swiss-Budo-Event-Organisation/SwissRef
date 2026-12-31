from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db import connection
from django.db import transaction
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from audit.models import LogEntry
from ref_sys.tests.factories import make_superuser
from ref_sys.tests.factories import member_of
from shop.models import Category
from shop.models import Item
from shop.models import Variant
from shop.models import VatRate


def make_item(name="Tie", **kwargs):
    fields = {
        "category": Category.objects.get_or_create(name="Clothing")[0],
        "description": "A tie.",
        "price": Decimal("25.00"),
        "vat_rate": VatRate.objects.get(name="Normal rate"),
        **kwargs,
    }
    return Item.objects.create(name=name, **fields)


class CatalogueDefaultsTests(TestCase):
    def test_vat_rates_to_start_with(self):
        self.assertEqual(
            list(VatRate.objects.values_list("rate", flat=True)),
            [Decimal("0"), Decimal("2.6"), Decimal("3.8"), Decimal("8.1")],
        )

    def test_logisticians_keep_the_catalogue(self):
        user = member_of("logistics", "Shop logistics")
        for perm in ("add_category", "change_item", "delete_variant", "view_vatrate"):
            with self.subTest(perm=perm):
                self.assertTrue(user.has_perm(f"shop.{perm}"))
        self.assertFalse(user.has_perm("shop.change_vatrate"))

    def test_other_groups_get_nothing_of_the_shop(self):
        others = Group.objects.exclude(name__in=["Shop logistics", "Shop customers"])
        self.assertFalse(
            others.filter(permissions__content_type__app_label="shop").exists()
        )


class DefaultVatRateTests(TestCase):
    def rate(self, name):
        return VatRate.objects.get(name=name)

    def mark(self, name):
        rate = self.rate(name)
        rate.is_default = True
        rate.full_clean()
        rate.save()

    def test_first_rate_without_a_default(self):
        self.assertEqual(Item().vat_rate, self.rate("No VAT"))
        self.rate("No VAT").delete()
        self.assertEqual(Item().vat_rate, self.rate("Reduced rate"))

    def test_marked_rate_is_the_default(self):
        self.mark("Normal rate")
        self.assertEqual(Item().vat_rate, self.rate("Normal rate"))

    def test_marking_another_rate_moves_the_mark(self):
        self.mark("Normal rate")
        self.mark("Reduced rate")
        marked = VatRate.objects.filter(is_default=True)
        self.assertEqual(list(marked), [self.rate("Reduced rate")])
        log = LogEntry.objects.filter(
            target_type__model="vatrate", target_id=self.rate("Normal rate").pk
        )
        self.assertEqual(log.count(), 2)

    def test_database_allows_one_default(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            VatRate.objects.update(is_default=True)

    def test_no_rates(self):
        VatRate.objects.all().delete()
        self.assertIsNone(Item().vat_rate_id)


class CatalogueModelTests(TestCase):
    def test_new_item_is_hidden(self):
        self.assertEqual(make_item().state, Item.State.HIDDEN)

    def test_price_cannot_be_negative(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_item(price=Decimal("-1"))

    def test_personalised_item_must_be_made_to_order(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_item(personalised=True)
        make_item(personalised=True, made_to_order=True)

    def test_one_variant_per_size(self):
        item = make_item()
        Variant.objects.create(item=item, size="M")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Variant.objects.create(item=item, size="M")

    def test_category_cannot_be_below_itself(self):
        top = Category.objects.create(name="Clothing")
        middle = Category.objects.create(name="Shirts", parent=top)
        bottom = Category.objects.create(name="Polo shirts", parent=middle)
        bottom.full_clean()
        for parent in (top, bottom):
            with self.subTest(parent=parent.name):
                top.parent = parent
                with self.assertRaises(ValidationError) as caught:
                    top.full_clean()
                self.assertIn("parent", caught.exception.message_dict)

    def test_changes_are_logged(self):
        item = make_item()
        variant = Variant.objects.create(item=item, size="M")
        for obj in (item.category, item, variant):
            with self.subTest(model=type(obj).__name__):
                self.assertTrue(
                    LogEntry.objects.filter(
                        target_type__model=obj._meta.model_name, target_id=obj.pk
                    ).exists()
                )


class ItemAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(make_superuser())
        self.category = Category.objects.create(name="Clothing")

    def post(self, sizes):
        data = {
            "category": self.category.pk,
            "name": "Jacket",
            "description": "A jacket.",
            "price": "80.00",
            "vat_rate": VatRate.objects.get(name="Normal rate").pk,
            "state": Item.State.AVAILABLE,
            "personalisation_max_length": "30",
            "variants-TOTAL_FORMS": str(len(sizes)),
            "variants-INITIAL_FORMS": "0",
        }
        for index, size in enumerate(sizes):
            data[f"variants-{index}-size"] = size
            data[f"variants-{index}-position"] = str(index + 1)
            data[f"variants-{index}-active"] = "on"
            data[f"variants-{index}-minimum"] = "0"
        return self.client.post(reverse("admin:shop_item_add"), data)

    def test_item_without_sizes_gets_one_variant(self):
        self.assertEqual(self.post([]).status_code, 302)
        variants = Item.objects.get().variants.all()
        self.assertEqual([variant.size for variant in variants], [""])

    def test_sizes(self):
        self.assertEqual(self.post(["S", "M"]).status_code, 302)
        variants = Item.objects.get().variants.all()
        self.assertEqual([variant.size for variant in variants], ["S", "M"])

    def test_blank_size_cannot_stand_beside_sizes(self):
        response = self.post(["", "M"])
        self.assertContains(response, "Give every variant a size")
        self.assertFalse(Item.objects.exists())


class QueryCountTests(TestCase):
    """The queries don't grow with the number of items, sizes or categories."""

    def setUp(self):
        self.client.force_login(make_superuser())
        self.category = Category.objects.create(name="Top")
        self.item = make_item(category=self.category)
        self.added = 0

    def add(self, count):
        """Nest more categories, each with an item, and add as many sizes."""
        for _ in range(count):
            self.added += 1
            self.category = Category.objects.create(
                name=f"Category {self.added}", parent=self.category
            )
            make_item(f"Item {self.added}", category=self.category)
            Variant.objects.create(item=self.item, size=f"S{self.added}")

    def count(self, action):
        with CaptureQueriesContext(connection) as queries:
            action()
        return len(queries)

    def assert_constant(self, action):
        self.add(2)
        # The first call may fill caches, such as that of content types.
        action()
        few = self.count(action)
        self.add(10)
        self.assertEqual(self.count(action), few)

    def test_admin_pages(self):
        pages = {
            "items": lambda: reverse("admin:shop_item_changelist"),
            "item": lambda: reverse("admin:shop_item_change", args=[self.item.pk]),
            "new item": lambda: reverse("admin:shop_item_add"),
            "categories": lambda: reverse("admin:shop_category_changelist"),
            "category": lambda: reverse(
                "admin:shop_category_change", args=[self.category.pk]
            ),
        }
        for name, url in pages.items():
            with self.subTest(page=name):
                self.assert_constant(
                    lambda url=url: self.assertEqual(
                        self.client.get(url()).status_code, 200
                    )
                )

    def test_category_validation(self):
        self.assert_constant(
            lambda: Category.objects.get(pk=self.category.pk).full_clean()
        )
