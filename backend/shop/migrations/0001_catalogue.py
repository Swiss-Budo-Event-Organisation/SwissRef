"""
The shop's catalogue, with the group of the logisticians, who keep it, and the
VAT rates of Switzerland to start with. Group and rates can be changed in the
Django admin; who is in the group is chosen by hand.
"""

from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.contrib.auth.management import create_permissions
from django.db import migrations
from django.db import models
from django.db.models import Q

import shop.models

GROUP = "Shop logistics"
PERMISSIONS = [
    f"{action}_{model}"
    for model in ("category", "item", "variant")
    for action in ("add", "change", "delete", "view")
] + ["view_vatrate"]
VAT_RATES = [
    ("No VAT", Decimal("0")),
    ("Reduced rate", Decimal("2.6")),
    ("Accommodation", Decimal("3.8")),
    ("Normal rate", Decimal("8.1")),
]


def create(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    # Permissions are normally created after all migrations ran (post_migrate).
    app_config = apps.get_app_config("shop")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0, using=db_alias)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    query = Q(content_type__app_label="shop", codename__in=PERMISSIONS)
    group, _ = Group.objects.using(db_alias).get_or_create(name=GROUP)
    group.permissions.add(*Permission.objects.using(db_alias).filter(query))

    VatRate = apps.get_model("shop", "VatRate")
    for name, rate in VAT_RATES:
        VatRate.objects.using(db_alias).get_or_create(
            name=name, defaults={"rate": rate}
        )


def remove(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    # The group stays, empty: deleting it would reach into other apps' tables.
    for group in Group.objects.using(db_alias).filter(name=GROUP):
        group.permissions.clear()
        group.user_set.clear()


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.CreateModel(
            name="Category",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "name",
                    models.CharField(max_length=50, unique=True, verbose_name="Name"),
                ),
                (
                    "name_de",
                    models.CharField(
                        blank=True, max_length=50, verbose_name="Name (German)"
                    ),
                ),
                (
                    "name_fr",
                    models.CharField(
                        blank=True, max_length=50, verbose_name="Name (French)"
                    ),
                ),
                (
                    "parent",
                    models.ForeignKey(
                        blank=True,
                        default=None,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="children",
                        to="shop.category",
                        verbose_name="Next higher category",
                    ),
                ),
            ],
            options={
                "verbose_name": "Shop category",
                "verbose_name_plural": "Shop categories",
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="VatRate",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "name",
                    models.CharField(max_length=50, unique=True, verbose_name="Name"),
                ),
                (
                    "rate",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=4,
                        validators=[
                            django.core.validators.MinValueValidator(0),
                            django.core.validators.MaxValueValidator(Decimal("99.99")),
                        ],
                        verbose_name="Rate (%)",
                    ),
                ),
                (
                    "is_default",
                    models.BooleanField(
                        default=False,
                        help_text="New items start with this rate. Without a default, "
                        "they start with the first rate of the list.",
                        verbose_name="Default rate",
                    ),
                ),
            ],
            options={
                "verbose_name": "VAT rate",
                "verbose_name_plural": "VAT rates",
                "ordering": ["rate", "name"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("rate__gte", 0)),
                        name="shop_vat_rate_not_negative",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("is_default", True)),
                        fields=("is_default",),
                        name="shop_one_default_vat_rate",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Item",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=100, verbose_name="Name")),
                (
                    "name_de",
                    models.CharField(
                        blank=True, max_length=100, verbose_name="Name (German)"
                    ),
                ),
                (
                    "name_fr",
                    models.CharField(
                        blank=True, max_length=100, verbose_name="Name (French)"
                    ),
                ),
                ("description", models.TextField(verbose_name="Description")),
                (
                    "description_de",
                    models.TextField(blank=True, verbose_name="Description (German)"),
                ),
                (
                    "description_fr",
                    models.TextField(blank=True, verbose_name="Description (French)"),
                ),
                (
                    "info",
                    models.TextField(
                        blank=True,
                        help_text="Shown prominently on the page of the item.",
                        verbose_name="Notice",
                    ),
                ),
                (
                    "info_de",
                    models.TextField(
                        blank=True,
                        help_text="Shown prominently on the page of the item.",
                        verbose_name="Notice (German)",
                    ),
                ),
                (
                    "info_fr",
                    models.TextField(
                        blank=True,
                        help_text="Shown prominently on the page of the item.",
                        verbose_name="Notice (French)",
                    ),
                ),
                (
                    "price",
                    models.DecimalField(
                        decimal_places=2,
                        help_text="Including VAT.",
                        max_digits=8,
                        validators=[django.core.validators.MinValueValidator(0)],
                        verbose_name="Price (CHF)",
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("available", "Available"),
                            ("unavailable", "Currently unavailable"),
                            ("hidden", "Hidden"),
                        ],
                        default="hidden",
                        max_length=20,
                        verbose_name="State",
                    ),
                ),
                (
                    "personalised",
                    models.BooleanField(default=False, verbose_name="Personalised"),
                ),
                (
                    "personalisation_label",
                    models.CharField(
                        blank=True,
                        max_length=100,
                        verbose_name="Label of the personalisation text",
                    ),
                ),
                (
                    "personalisation_label_de",
                    models.CharField(
                        blank=True,
                        max_length=100,
                        verbose_name="Label of the personalisation text (German)",
                    ),
                ),
                (
                    "personalisation_label_fr",
                    models.CharField(
                        blank=True,
                        max_length=100,
                        verbose_name="Label of the personalisation text (French)",
                    ),
                ),
                (
                    "personalisation_max_length",
                    models.PositiveSmallIntegerField(
                        default=30,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(100),
                        ],
                        verbose_name="Longest personalisation text",
                    ),
                ),
                (
                    "made_to_order",
                    models.BooleanField(
                        default=False,
                        help_text="No stock is kept; it is procured for each order.",
                        verbose_name="Made to order",
                    ),
                ),
                ("created", models.DateTimeField(auto_now_add=True)),
                ("modified", models.DateTimeField(auto_now=True)),
                (
                    "category",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="items",
                        to="shop.category",
                        verbose_name="Category",
                    ),
                ),
                (
                    "vat_rate",
                    models.ForeignKey(
                        default=shop.models.default_vat_rate,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="items",
                        to="shop.vatrate",
                        verbose_name="VAT rate",
                    ),
                ),
            ],
            options={
                "verbose_name": "Item",
                "verbose_name_plural": "Items",
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="Variant",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "size",
                    models.CharField(
                        blank=True,
                        help_text="Empty for an item without sizes.",
                        max_length=20,
                        verbose_name="Size",
                    ),
                ),
                (
                    "position",
                    models.PositiveSmallIntegerField(
                        default=0,
                        help_text="The sizes are listed in this order.",
                        verbose_name="Position",
                    ),
                ),
                ("active", models.BooleanField(default=True, verbose_name="Active")),
                (
                    "item",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="variants",
                        to="shop.item",
                        verbose_name="Item",
                    ),
                ),
            ],
            options={
                "verbose_name": "Variant",
                "verbose_name_plural": "Variants",
                "ordering": ["item", "position", "pk"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("item", "size"),
                        name="shop_one_variant_per_size",
                        violation_error_message="The item already has this size.",
                    )
                ],
            },
        ),
        migrations.AddConstraint(
            model_name="item",
            constraint=models.CheckConstraint(
                condition=models.Q(("price__gte", 0)),
                name="shop_item_price_not_negative",
            ),
        ),
        migrations.AddConstraint(
            model_name="item",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("personalised", False), ("made_to_order", True), _connector="OR"
                ),
                name="shop_personalised_item_made_to_order",
                violation_error_message="Personalised items are made to order.",
            ),
        ),
        migrations.RunPython(create, remove),
    ]
