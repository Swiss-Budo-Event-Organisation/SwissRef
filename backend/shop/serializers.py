"""
The catalogue as the API reads and writes it. Texts come in all languages;
the frontend shows the one of the user, or the English one.
"""

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

import audit
from shop.models import Category
from shop.models import Item
from shop.models import Variant
from shop.models import VatRate
from shop.models import default_vat_rate


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "name_de", "name_fr", "parent"]

    def validate_parent(self, parent: Category | None) -> Category | None:
        """Keep the categories a tree.

        Args:
            parent: The category above.

        Returns:
            The category above.

        Raises:
            ValidationError: If the category would be above itself.
        """
        category = Category(pk=self.instance and self.instance.pk, parent=parent)
        try:
            category.clean()
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.message_dict["parent"]) from error
        return parent


class VatRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = VatRate
        fields = ["id", "name", "rate", "is_default"]


class VariantSerializer(serializers.ModelSerializer):
    # Sent back to change a size; without it, the size is a new one.
    id = serializers.IntegerField(required=False)

    class Meta:
        model = Variant
        fields = ["id", "size", "active"]


class ItemSerializer(serializers.ModelSerializer):
    # In the order they are listed in. Without any, the item has no sizes.
    variants = VariantSerializer(many=True, required=False)

    class Meta:
        model = Item
        fields = [
            "id",
            "category",
            "name",
            "name_de",
            "name_fr",
            "description",
            "description_de",
            "description_fr",
            "info",
            "info_de",
            "info_fr",
            "price",
            "vat_rate",
            "state",
            "personalised",
            "personalisation_label",
            "personalisation_label_de",
            "personalisation_label_fr",
            "personalisation_max_length",
            "made_to_order",
            "variants",
        ]

    def validate_variants(self, rows: list[dict]) -> list[dict]:
        """Allow sizes or one variant without a size, each size once.

        Args:
            rows: The variants sent.

        Returns:
            The variants.

        Raises:
            ValidationError: If sizes are missing or repeated, or a variant is
                not one of the item's.
        """
        sizes = [row.get("size", "") for row in rows]
        if len(sizes) > 1 and "" in sizes:
            raise serializers.ValidationError(
                _("Give every variant a size, or keep a single one without a size.")
            )
        repeated = serializers.ValidationError(_("The item already has this size."))
        if len(set(sizes)) < len(sizes):
            raise repeated
        stored = {}
        if self.instance is not None:
            stored = {v.pk: v.size for v in self.instance.variants.all()}
        ids = [row["id"] for row in rows if "id" in row]
        if len(set(ids)) < len(ids) or not set(ids) <= stored.keys():
            raise serializers.ValidationError(_("This is not a size of the item."))
        # One statement renames them all, so a size cannot move to another
        # variant in the same step.
        for row in rows:
            size = row.get("size", "")
            if any(stored[pk] == size for pk in ids if pk != row.get("id")):
                raise repeated
        return rows

    def validate(self, attrs: dict) -> dict:
        """Check the rules that involve several fields.

        Args:
            attrs: The values sent.

        Returns:
            The values.

        Raises:
            ValidationError: If a personalised item would not be made to order,
                or there is no VAT rate to start a new item with.
        """
        personalised, made_to_order = (
            attrs.get(name, getattr(self.instance, name, False))
            for name in ("personalised", "made_to_order")
        )
        if personalised and not made_to_order:
            raise serializers.ValidationError(
                {"made_to_order": _("Personalised items are made to order.")}
            )
        if self.instance is None and "vat_rate" not in attrs:
            if default_vat_rate() is None:
                raise serializers.ValidationError(
                    {"vat_rate": _("There is no VAT rate yet.")}
                )
        return attrs

    @transaction.atomic
    def create(self, validated_data: dict) -> Item:
        """Create the item with its sizes.

        Args:
            validated_data: The values of the item.

        Returns:
            The item.
        """
        rows = validated_data.pop("variants", [])
        item = super().create(validated_data)
        _save_variants(item, rows)
        return item

    @transaction.atomic
    def update(self, instance: Item, validated_data: dict) -> Item:
        """Change the item and, if sent, its sizes.

        Args:
            instance: The item.
            validated_data: The new values.

        Returns:
            The item.
        """
        rows = validated_data.pop("variants", None)
        item = super().update(instance, validated_data)
        if rows is not None:
            _save_variants(item, rows)
        return item


def _save_variants(item: Item, rows: list[dict[str, Any]]) -> None:
    """Make the variants of the item those sent, in that order.

    Each kind of change takes one query, however many sizes there are.

    Args:
        item: The item.
        rows: The variants, with the id of those to keep.
    """
    stored = {variant.pk: variant for variant in item.variants.all()}
    if not rows:
        # An item without sizes keeps, or gets, one variant without a size.
        rows = [{"id": v.pk} for v in stored.values() if not v.size][:1] or [{}]
    kept, changed, new = set(), [], []
    for position, row in enumerate(rows):
        values = {**row, "position": position}
        pk = values.pop("id", None)
        if pk is None:
            new.append(Variant(item=item, **values))
            continue
        variant = stored[pk]
        kept.add(pk)
        if any(getattr(variant, name) != value for name, value in values.items()):
            for name, value in values.items():
                setattr(variant, name, value)
            variant.item = item
            changed.append(variant)
    # Removed ones first, so their sizes are free again.
    removed = Variant.objects.filter(pk__in=stored.keys() - kept)
    audit.bulk_delete(removed, select_related=["item"])
    audit.bulk_save(changed, ["size", "active", "position"])
    audit.bulk_create(Variant, new)
