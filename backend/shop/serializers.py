"""
The catalogue as the API reads and writes it. Texts come in all languages;
the frontend shows the one of the user, or the English one.
"""

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import ProtectedError
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

import audit
from accounts.users import display_name
from shop.collection import is_collection
from shop.cycle_invoice import connected
from shop.models import Category
from shop.models import CollectionPoint
from shop.models import Delivery
from shop.models import DeliveryLine
from shop.models import Invoice
from shop.models import Item
from shop.models import Order
from shop.models import OrderLine
from shop.models import StockCorrection
from shop.models import Variant
from shop.models import VatRate
from shop.models import default_vat_rate
from shop.orders import cancel
from shop.orders import hand_over
from shop.orders import place_order
from shop.stock import book_correction
from shop.stock import book_delivery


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
    # The amounts are for those who keep the stock; see StockSerializer.
    in_stock = serializers.SerializerMethodField()

    class Meta:
        model = Variant
        fields = ["id", "size", "active", "in_stock", "expected_on"]
        read_only_fields = ["expected_on"]

    def get_in_stock(self, variant: Variant) -> bool:
        """Tell whether the size can be had without waiting.

        Args:
            variant: The variant.

        Returns:
            Whether it is made to order or some are free in stock.
        """
        return variant.item.made_to_order or variant.on_hand > variant.reserved


CYCLE_PRODUCT_FIELDS = ["cycle_product", "cycle_product_de", "cycle_product_fr"]


class ItemSerializer(serializers.ModelSerializer):
    # In the order they are listed in. Without any, the item has no sizes.
    variants = VariantSerializer(many=True, required=False)
    # Whether the shop says that the price includes VAT.
    with_vat = serializers.SerializerMethodField()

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
            "with_vat",
            "state",
            "personalised",
            "personalisation_label",
            "personalisation_label_de",
            "personalisation_label_fr",
            "personalisation_max_length",
            "made_to_order",
            "variants",
            *CYCLE_PRODUCT_FIELDS,
        ]

    def to_representation(self, item: Item) -> dict:
        """Show the products of the invoicing tool to the logistics only."""
        data = super().to_representation(item)
        request = self.context.get("request")
        if not request or not request.user.has_perm("shop.change_item"):
            for name in CYCLE_PRODUCT_FIELDS:
                del data[name]
        return data

    def get_with_vat(self, item: Item) -> bool:
        """Whether the price of the item includes VAT.

        Args:
            item: The item, with its VAT rate loaded.

        Returns:
            Whether its rate is above 0 %.
        """
        return item.vat_rate.rate > 0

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

    def _keep_out_of_stock(self, attrs: dict) -> None:
        """Keep "out of stock" to what the stock sets.

        Editing an item that is out of stock leaves it so, unless it is made
        to order now or set to unavailable or hidden.

        Args:
            attrs: The values sent.

        Raises:
            ValidationError: If an item is set to out of stock by hand.
        """
        out = Item.State.OUT_OF_STOCK
        was_out = self.instance is not None and self.instance.state == out
        state = attrs.get("state")
        if state == out and not was_out:
            raise serializers.ValidationError(
                {"state": [_("This follows from the stock.")]}
            )
        if was_out and state in (None, *Item.ORDERABLE):
            made = attrs.get("made_to_order", self.instance.made_to_order)
            attrs["state"] = Item.State.AVAILABLE if made else out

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
        if made_to_order and self.instance is not None:
            if any(variant.on_hand for variant in self.instance.variants.all()):
                raise serializers.ValidationError(
                    {"made_to_order": _("There is still stock of this item.")}
                )
        if self.instance is not None and made_to_order != self.instance.made_to_order:
            if OrderLine.objects.filter(
                variant__item=self.instance, order__status__in=Order.OPEN
            ).exists():
                raise serializers.ValidationError(
                    {"made_to_order": _("There are open orders of this item.")}
                )
        if self.instance is None and "vat_rate" not in attrs:
            if default_vat_rate() is None:
                raise serializers.ValidationError(
                    {"vat_rate": _("There is no VAT rate yet.")}
                )
        self._keep_out_of_stock(attrs)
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
    try:
        audit.bulk_delete(removed, select_related=["item"])
    except ProtectedError as error:
        raise serializers.ValidationError(
            {"variants": [_("A size with bookings cannot be removed. Switch it off.")]}
        ) from error
    audit.bulk_save(changed, ["size", "active", "position"])
    audit.bulk_create(Variant, new)


class StockSerializer(serializers.ModelSerializer):
    """The stock of one size; its minimum and expected date can be set."""

    name = serializers.CharField(source="item.name", read_only=True)
    name_de = serializers.CharField(source="item.name_de", read_only=True)
    name_fr = serializers.CharField(source="item.name_fr", read_only=True)
    state = serializers.CharField(source="item.state", read_only=True)
    category = serializers.IntegerField(source="item.category_id", read_only=True)

    class Meta:
        model = Variant
        fields = [
            "id",
            "item",
            "name",
            "name_de",
            "name_fr",
            "state",
            "category",
            "size",
            "active",
            "on_hand",
            "reserved",
            "waiting",
            "minimum",
            "expected_on",
        ]
        read_only_fields = ["item", "size", "active", "on_hand", "reserved", "waiting"]


# The most sizes changed at once.
MAX_BULK = 1000


class StockBulkSerializer(serializers.Serializer):
    """The minimum or expected date of several sizes; what is left out stays."""

    variants = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=False, max_length=MAX_BULK
    )
    minimum = serializers.IntegerField(required=False, min_value=0, max_value=100000)
    expected_on = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs: dict) -> dict:
        """Look the sizes up together and see that something is to be set.

        Args:
            attrs: The values sent.

        Returns:
            The values, with the variants.

        Raises:
            ValidationError: If there is nothing to set, or no stock is kept
                of one of the sizes.
        """
        fields = [name for name in ("minimum", "expected_on") if name in attrs]
        if not fields:
            raise serializers.ValidationError(_("Choose what to change."))
        ids = set(attrs["variants"])
        variants = list(_stocked().select_related("item").filter(pk__in=ids))
        if len(variants) != len(ids):
            raise serializers.ValidationError(
                _("No stock is kept of one of these sizes.")
            )
        return {**attrs, "variants": variants, "fields": fields}

    def save(self) -> None:
        """Set the values on all of the sizes."""
        fields = self.validated_data["fields"]
        variants = self.validated_data["variants"]
        for variant in variants:
            for name in fields:
                setattr(variant, name, self.validated_data[name])
        audit.bulk_save(variants, fields)


def _stocked() -> QuerySet:
    """Give the variants stock is kept of."""
    return Variant.objects.filter(item__made_to_order=False)


class DeliveryLineSerializer(serializers.ModelSerializer):
    # Checked together for all lines, to not look each one up by itself. Stock
    # arrives as a variant, made-to-order goods for an order line.
    variant = serializers.IntegerField(source="variant_id", required=False)
    order_line = serializers.IntegerField(
        source="order_line_id", required=False, allow_null=True
    )

    class Meta:
        model = DeliveryLine
        fields = ["variant", "order_line", "quantity"]


class DeliverySerializer(serializers.ModelSerializer):
    lines = DeliveryLineSerializer(many=True, allow_empty=False)

    class Meta:
        model = Delivery
        fields = ["id", "received_on", "note", "lines"]

    def validate_lines(self, lines: list[dict]) -> list[dict]:
        """Allow each stocked size and each made-to-order line once.

        Args:
            lines: The lines sent.

        Returns:
            The lines with their variants and order lines.

        Raises:
            ValidationError: If a size or order line is repeated, no stock is
                kept of a size, or an order line is not made to order.
        """
        ids = [x.get("variant_id") for x in lines if not x.get("order_line_id")]
        wanted = [x["order_line_id"] for x in lines if x.get("order_line_id")]
        if len(set(ids)) < len(ids) or len(set(wanted)) < len(wanted):
            raise serializers.ValidationError(_("A size is listed twice."))
        variants = _stocked().in_bulk([pk for pk in ids if pk is not None])
        if len(variants) < len(ids):
            raise serializers.ValidationError(_("No stock is kept of this."))
        ordered = (
            OrderLine.objects.filter(variant__item__made_to_order=True)
            .select_related("variant")
            .in_bulk(wanted)
        )
        if len(ordered) < len(wanted):
            raise serializers.ValidationError(_("This is not made to order."))
        result = []
        for line in lines:
            order_line = ordered.get(line.get("order_line_id"))
            result.append(
                {
                    "variant": order_line.variant
                    if order_line
                    else variants[line["variant_id"]],
                    "order_line": order_line,
                    "quantity": line["quantity"],
                }
            )
        return result

    def create(self, validated_data: dict) -> Delivery:
        """Book the delivery.

        Args:
            validated_data: The values and lines of the delivery.

        Returns:
            The delivery, with its lines.
        """
        delivery = book_delivery(validated_data.pop("lines"), **validated_data)
        return Delivery.objects.prefetch_related("lines").get(pk=delivery.pk)


class StockCorrectionSerializer(serializers.ModelSerializer):
    variant = serializers.PrimaryKeyRelatedField(
        queryset=Variant.objects.filter(item__made_to_order=False)
    )
    # Also makes the item of the size available or unavailable.
    available = serializers.BooleanField(
        write_only=True, required=False, allow_null=True, default=None
    )

    class Meta:
        model = StockCorrection
        fields = ["id", "variant", "quantity", "reason", "created", "available"]

    def validate_quantity(self, quantity: int) -> int:
        """Refuse a change of nothing.

        Args:
            quantity: The change.

        Returns:
            The change.

        Raises:
            ValidationError: If it is zero.
        """
        if quantity == 0:
            raise serializers.ValidationError(_("Enter a change other than 0."))
        return quantity

    def create(self, validated_data: dict) -> StockCorrection:
        """Book the correction.

        Args:
            validated_data: The values of the correction.

        Returns:
            The correction.
        """
        return book_correction(**validated_data)


# The most lines in an order, and the most pieces in a line.
MAX_LINES = 50
MAX_QUANTITY = 99


class OrderLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderLine
        fields = [
            "id",
            "name",
            "name_de",
            "name_fr",
            "size",
            "price",
            "personalisation",
            "quantity",
            "cancelled",
            "handed_over",
            "reserved",
        ]


class OrderSerializer(serializers.ModelSerializer):
    lines = OrderLineSerializer(many=True, read_only=True)
    event = serializers.SerializerMethodField()
    # Of what is not cancelled.
    total = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "status",
            "remark",
            "event",
            "cancel_reason",
            "created",
            "total",
            "lines",
        ]

    def get_event(self, order: Order) -> dict | None:
        """Give the event chosen for collecting.

        Args:
            order: The order, with its event and collection point loaded.

        Returns:
            The id, name and start of the event, and whether orders can still
            be collected there; None if none was chosen.
        """
        event = order.event
        if event is None:
            return None
        return {
            "id": event.pk,
            "name": event.name,
            "start": event.start,
            "available": is_collection(event),
        }

    def get_total(self, order: Order) -> str:
        """Add up what is not cancelled.

        Args:
            order: The order.

        Returns:
            The total in CHF.
        """
        total = sum(line.price * line.remaining for line in order.lines.all())
        return f"{total:.2f}"


class NewOrderLineSerializer(serializers.Serializer):
    variant = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_QUANTITY)
    # The price the user saw.
    price = serializers.DecimalField(max_digits=8, decimal_places=2)
    personalisation = serializers.CharField(
        allow_blank=True, default="", max_length=100
    )


class NewOrderSerializer(serializers.Serializer):
    key = serializers.UUIDField()
    remark = serializers.CharField(allow_blank=True, default="", max_length=500)
    lines = NewOrderLineSerializer(many=True, allow_empty=False, max_length=MAX_LINES)
    event = serializers.IntegerField(required=False, allow_null=True, default=None)

    def create(self, validated_data: dict) -> Order:
        """Place the order.

        Args:
            validated_data: The order as sent, and its user.

        Returns:
            The order.
        """
        order, _created = place_order(
            validated_data["user"],
            validated_data["key"],
            validated_data["remark"],
            validated_data["lines"],
            validated_data["event"],
        )
        return order


class CancelLineSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1)


class CancelOrderSerializer(serializers.Serializer):
    # Without lines, all of the order is cancelled.
    lines = CancelLineSerializer(many=True, required=False, allow_empty=False)

    def update(self, order: Order, validated_data: dict) -> Order:
        """Cancel the pieces.

        Args:
            order: The order.
            validated_data: The pieces to cancel.

        Returns:
            The order.
        """
        rows = validated_data.get("lines")
        cancel(order, rows and {row["id"]: row["quantity"] for row in rows})
        return order


class ManagedOrderSerializer(OrderSerializer):
    """An order with who placed it, for those who process it."""

    user_name = serializers.SerializerMethodField()

    class Meta(OrderSerializer.Meta):
        fields = [*OrderSerializer.Meta.fields, "user_name"]

    def get_user_name(self, order: Order) -> str:
        """Give the name of who ordered.

        Args:
            order: The order.

        Returns:
            The name.
        """
        return display_name(order.user)


class HandOverSerializer(serializers.Serializer):
    # Without lines, all that is ready is handed over.
    lines = CancelLineSerializer(many=True, required=False, allow_empty=False)

    def update(self, order: Order, validated_data: dict) -> Order:
        """Hand the pieces over.

        Args:
            order: The order.
            validated_data: The pieces.

        Returns:
            The order.
        """
        rows = validated_data.get("lines")
        hand_over(order, rows and {row["id"]: row["quantity"] for row in rows})
        return order


class ShopCancelSerializer(CancelOrderSerializer):
    reason = serializers.CharField(max_length=200)

    def update(self, order: Order, validated_data: dict) -> Order:
        """Cancel the pieces for the reason given.

        Args:
            order: The order.
            validated_data: The pieces and the reason.

        Returns:
            The order.
        """
        rows = validated_data.get("lines")
        cancel(
            order,
            rows and {row["id"]: row["quantity"] for row in rows},
            validated_data["reason"],
        )
        return order


class MadeToOrderSerializer(serializers.ModelSerializer):
    """A line waiting for goods to be made for it."""

    waiting = serializers.SerializerMethodField()

    class Meta:
        model = OrderLine
        fields = [
            "id",
            "order",
            "name",
            "name_de",
            "name_fr",
            "size",
            "personalisation",
            "waiting",
        ]

    def get_waiting(self, line: OrderLine) -> int:
        """Count the pieces that have not arrived.

        Args:
            line: The line.

        Returns:
            The pieces.
        """
        return line.outstanding - line.reserved


class OrderEventSerializer(serializers.Serializer):
    event = serializers.IntegerField(allow_null=True)


class CollectionEventSerializer(serializers.ModelSerializer):
    """A collection event as it is chosen from."""

    id = serializers.IntegerField(source="event_id")
    name = serializers.CharField(source="event.name")
    start = serializers.DateTimeField(source="event.start")

    class Meta:
        model = CollectionPoint
        fields = ["id", "name", "start", "order_until"]


class CollectionPointSerializer(serializers.ModelSerializer):
    class Meta:
        model = CollectionPoint
        fields = ["order_until"]


class InvoiceLineSerializer(serializers.ModelSerializer):
    quantity = serializers.IntegerField(source="remaining")

    class Meta:
        model = OrderLine
        fields = [
            "id",
            "name",
            "name_de",
            "name_fr",
            "size",
            "personalisation",
            "quantity",
            "price",
        ]


class InvoiceSerializer(serializers.ModelSerializer):
    number = serializers.IntegerField(source="order_id")
    user_name = serializers.SerializerMethodField()
    ordered = serializers.DateTimeField(source="order.created")
    total = serializers.DecimalField(max_digits=10, decimal_places=2)
    lines = serializers.SerializerMethodField()
    can_send = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            "id",
            "number",
            "user_name",
            "ordered",
            "total",
            "amount",
            "reference",
            "lines",
            "step",
            "send_error",
            "send_status",
            "can_send",
            "new_contact",
        ]

    def to_representation(self, invoice: Invoice) -> dict:
        """Add the user's contact of the invoicing tool for those who invoice.

        Args:
            invoice: The invoice, with the account of its user loaded.

        Returns:
            The data, with `contact_id` and whether the invoice keeps another
            one (`keeps_contact`) if the user may change invoices.
        """
        data = super().to_representation(invoice)
        request = self.context.get("request")
        if request and request.user.has_perm("shop.change_invoice"):
            account = getattr(invoice.order.user, "account", None)
            saved = account.cycle_contact_id if account else None
            data["contact_id"] = str(saved) if saved else None
            data["keeps_contact"] = bool(invoice.contact) and invoice.contact != saved
        return data

    def get_can_send(self, invoice: Invoice) -> bool:
        """Whether the shop can still have Cycle Invoice do something with it."""
        done = invoice.step == Invoice.Step.CANCELLED or (
            invoice.step == Invoice.Step.SENT and invoice.total == invoice.amount
        )
        untouched = not invoice.step and invoice.invoiced
        return bool(connected() and not done and not untouched)

    def get_user_name(self, invoice: Invoice) -> str:
        """The name of the user who ordered."""
        return display_name(invoice.order.user)

    def get_lines(self, invoice: Invoice) -> list[dict]:
        """The lines with pieces that are not cancelled."""
        lines = [line for line in invoice.order.lines.all() if line.remaining]
        return InvoiceLineSerializer(lines, many=True).data


class InvoicedEntrySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    total = serializers.DecimalField(max_digits=10, decimal_places=2)
    reference = serializers.CharField(max_length=50, required=False, allow_blank=True)


class ContactChoiceSerializer(serializers.Serializer):
    # None for a new contact.
    contact = serializers.UUIDField(allow_null=True)


class MarkInvoicedSerializer(serializers.Serializer):
    invoices = InvoicedEntrySerializer(many=True, allow_empty=False)
