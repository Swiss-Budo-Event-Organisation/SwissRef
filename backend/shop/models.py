"""
The catalogue of the shop: items in a tree of categories, each with one
variant per size and a VAT rate; and the orders of the users.

Names and texts are entered in English. German and French are optional; where
one is missing, the English text is meant to be shown. Prices are in CHF and
include VAT.
"""

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
from django.core.validators import MinValueValidator
from django.db import models
from django.db import transaction
from django.utils.translation import gettext_lazy as _

import audit
from helper.models import Category as BaseCategory

# The longest text that can be allowed for personalising an item.
MAX_PERSONALISATION_LENGTH = 100


class Category(BaseCategory):
    """
    A category of items. Categories form a tree, so that the items shown can
    be narrowed down step by step. `name` is the English name.
    """

    name_de = models.CharField(
        max_length=50, blank=True, verbose_name=_("Name (German)")
    )
    name_fr = models.CharField(
        max_length=50, blank=True, verbose_name=_("Name (French)")
    )

    class Meta:
        ordering = ["name"]
        verbose_name = _("Shop category")
        verbose_name_plural = _("Shop categories")

    def clean(self) -> None:
        """Keep the categories a tree.

        Raises:
            ValidationError: If the category would be above itself.
        """
        super().clean()
        # All at once: walking up would take a query for every level.
        parents = dict(Category.objects.values_list("pk", "parent_id"))
        seen = set()
        above = self.parent_id
        while above is not None and above not in seen:
            if above == self.pk:
                raise ValidationError(
                    {"parent": _("A category cannot be below itself.")}
                )
            seen.add(above)
            above = parents.get(above)


class VatRate(models.Model):
    """A VAT rate items can have, in percent. Kept in the Django admin."""

    name = models.CharField(max_length=50, unique=True, verbose_name=_("Name"))
    rate = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(Decimal("99.99"))],
        verbose_name=_("Rate (%)"),
    )
    is_default = models.BooleanField(
        default=False,
        verbose_name=_("Default rate"),
        help_text=_(
            "New items start with this rate. Without a default, they start with "
            "the first rate of the list."
        ),
    )

    class Meta:
        ordering = ["rate", "name"]
        verbose_name = _("VAT rate")
        verbose_name_plural = _("VAT rates")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rate__gte=0), name="shop_vat_rate_not_negative"
            ),
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="shop_one_default_vat_rate",
            ),
        ]

    def __str__(self) -> str:
        """Describe the rate by name and percentage."""
        return f"{self.name} ({self.rate}%)"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Save the rate; a new default takes the mark off the one before.

        Args:
            *args: Arguments of the save.
            **kwargs: Keyword arguments of the save.
        """
        with transaction.atomic():
            if self.is_default:
                others = VatRate.objects.filter(is_default=True).exclude(pk=self.pk)
                audit.bulk_update(others, is_default=False)
            super().save(*args, **kwargs)

    def validate_constraints(self, exclude: set[str] | None = None) -> None:
        """Allow marking a rate while another is the default: saving moves it.

        Args:
            exclude: The names of fields not to check.
        """
        super().validate_constraints(exclude={*(exclude or ()), "is_default"})


def default_vat_rate() -> int | None:
    """Give the rate new items start with.

    Returns:
        The id of the rate marked as the default, else of the first rate in the
        list, which is ordered by rate and name; None if there is no rate.
    """
    rates = VatRate.objects.order_by("-is_default", "rate", "name")
    return rates.values_list("pk", flat=True).first()


class Item(models.Model):
    """
    Something that can be ordered. Its sizes are its variants. A personalised
    item gets a text of the orderer's choice, such as a name, and is always
    made to order: no stock is kept of it.
    """

    class State(models.TextChoices):
        # Shown and can be ordered.
        AVAILABLE = "available", _("Available")
        # As available, while no size has a piece free; set by shop.stock when
        # stock is booked or reserved, never by hand.
        OUT_OF_STOCK = "out_of_stock", _("Out of stock")
        # Shown, but no new orders.
        UNAVAILABLE = "unavailable", _("Currently unavailable")
        # Not shown in the shop.
        HIDDEN = "hidden", _("Hidden")

    # The states in which the item can be ordered.
    ORDERABLE = [State.AVAILABLE, State.OUT_OF_STOCK]

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="items",
        verbose_name=_("Category"),
    )
    name = models.CharField(max_length=100, verbose_name=_("Name"))
    name_de = models.CharField(
        max_length=100, blank=True, verbose_name=_("Name (German)")
    )
    name_fr = models.CharField(
        max_length=100, blank=True, verbose_name=_("Name (French)")
    )
    description = models.TextField(verbose_name=_("Description"))
    description_de = models.TextField(
        blank=True, verbose_name=_("Description (German)")
    )
    description_fr = models.TextField(
        blank=True, verbose_name=_("Description (French)")
    )
    info = models.TextField(
        blank=True,
        verbose_name=_("Notice"),
        help_text=_("Shown prominently on the page of the item."),
    )
    info_de = models.TextField(
        blank=True,
        verbose_name=_("Notice (German)"),
        help_text=_("Shown prominently on the page of the item."),
    )
    info_fr = models.TextField(
        blank=True,
        verbose_name=_("Notice (French)"),
        help_text=_("Shown prominently on the page of the item."),
    )
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name=_("Price (CHF)"),
        help_text=_("Including VAT."),
    )
    vat_rate = models.ForeignKey(
        VatRate,
        on_delete=models.PROTECT,
        default=default_vat_rate,
        related_name="items",
        verbose_name=_("VAT rate"),
    )
    state = models.CharField(
        max_length=20,
        choices=State,
        default=State.HIDDEN,
        verbose_name=_("State"),
    )
    personalised = models.BooleanField(default=False, verbose_name=_("Personalised"))
    personalisation_label = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Label of the personalisation text"),
    )
    personalisation_label_de = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Label of the personalisation text (German)"),
    )
    personalisation_label_fr = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Label of the personalisation text (French)"),
    )
    personalisation_max_length = models.PositiveSmallIntegerField(
        default=30,
        validators=[
            MinValueValidator(1),
            MaxValueValidator(MAX_PERSONALISATION_LENGTH),
        ],
        verbose_name=_("Longest personalisation text"),
    )
    # The product of the item in Cycle Invoice, per language of the user.
    # Without one for theirs, the first is used; without that, nothing is
    # passed on.
    cycle_product = models.UUIDField(
        null=True, blank=True, verbose_name=_("Cycle Invoice product")
    )
    cycle_product_de = models.UUIDField(
        null=True, blank=True, verbose_name=_("Cycle Invoice product (German)")
    )
    cycle_product_fr = models.UUIDField(
        null=True, blank=True, verbose_name=_("Cycle Invoice product (French)")
    )
    made_to_order = models.BooleanField(
        default=False,
        verbose_name=_("Made to order"),
        help_text=_("No stock is kept; it is procured for each order."),
    )
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("Item")
        verbose_name_plural = _("Items")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0), name="shop_item_price_not_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(personalised=False) | models.Q(made_to_order=True),
                name="shop_personalised_item_made_to_order",
                violation_error_message=_("Personalised items are made to order."),
            ),
        ]

    def __str__(self) -> str:
        """Return the English name of the item."""
        return self.name


class Variant(models.Model):
    """
    A size of an item. An item without sizes has a single variant with an
    empty size. A variant that is not active cannot be ordered.
    """

    item = models.ForeignKey(
        Item, on_delete=models.CASCADE, related_name="variants", verbose_name=_("Item")
    )
    size = models.CharField(
        max_length=20,
        blank=True,
        verbose_name=_("Size"),
        help_text=_("Empty for an item without sizes."),
    )
    position = models.PositiveSmallIntegerField(
        default=0,
        verbose_name=_("Position"),
        help_text=_("The sizes are listed in this order."),
    )
    active = models.BooleanField(default=True, verbose_name=_("Active"))
    # Changed only by deliveries and corrections, so each change has a record.
    on_hand = models.PositiveIntegerField(default=0, verbose_name=_("In stock"))
    # Kept by shop.stock.allocate from the open orders.
    reserved = models.PositiveIntegerField(
        default=0, editable=False, verbose_name=_("Reserved")
    )
    waiting = models.PositiveIntegerField(
        default=0, editable=False, verbose_name=_("Ordered, not in stock")
    )
    minimum = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Minimum stock"),
        help_text=_("Below this, the size is listed to restock."),
    )
    expected_on = models.DateField(
        null=True, blank=True, verbose_name=_("Expected delivery")
    )

    class Meta:
        ordering = ["item", "position", "pk"]
        verbose_name = _("Variant")
        verbose_name_plural = _("Variants")
        constraints = [
            models.UniqueConstraint(
                fields=["item", "size"],
                name="shop_one_variant_per_size",
                violation_error_message=_("The item already has this size."),
            )
        ]

    def __str__(self) -> str:
        """Describe the variant by item and size."""
        return f"{self.item} ({self.size})" if self.size else str(self.item)


class Delivery(models.Model):
    """Goods that arrived; booking them adds to the stock."""

    received_on = models.DateField(verbose_name=_("Received on"))
    note = models.CharField(max_length=200, blank=True, verbose_name=_("Note"))
    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
        verbose_name=_("Booked by"),
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_on", "-pk"]
        verbose_name = _("Delivery")
        verbose_name_plural = _("Deliveries")

    def __str__(self) -> str:
        """Describe the delivery by its date."""
        return f"{self.received_on:%Y-%m-%d}"


class DeliveryLine(models.Model):
    """How many of one size a delivery brought."""

    delivery = models.ForeignKey(
        Delivery,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("Delivery"),
    )
    variant = models.ForeignKey(
        Variant,
        on_delete=models.PROTECT,
        related_name="delivery_lines",
        verbose_name=_("Variant"),
    )
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)], verbose_name=_("Quantity")
    )
    # Made-to-order goods arrive for one line of an order.
    order_line = models.ForeignKey(
        "OrderLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="delivery_lines",
        verbose_name=_("Order line"),
    )

    class Meta:
        ordering = ["pk"]
        verbose_name = _("Delivery line")
        verbose_name_plural = _("Delivery lines")
        constraints = [
            models.UniqueConstraint(
                fields=["delivery", "variant"],
                condition=models.Q(order_line=None),
                name="shop_one_line_per_variant",
            ),
            models.UniqueConstraint(
                fields=["delivery", "order_line"],
                name="shop_one_line_per_order_line",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="shop_delivery_quantity_positive",
            ),
        ]

    def __str__(self) -> str:
        """Describe the line by quantity and variant."""
        return f"{self.quantity} x {self.variant}"


class StockCorrection(models.Model):
    """
    A change of the stock that is no delivery, such as the opening stock or a
    lost piece.
    """

    variant = models.ForeignKey(
        Variant,
        on_delete=models.PROTECT,
        related_name="corrections",
        verbose_name=_("Variant"),
    )
    quantity = models.IntegerField(
        verbose_name=_("Change"),
        help_text=_("Negative to take away."),
    )
    reason = models.CharField(max_length=200, verbose_name=_("Reason"))
    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
        verbose_name=_("Booked by"),
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]
        verbose_name = _("Stock correction")
        verbose_name_plural = _("Stock corrections")
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(quantity=0), name="shop_correction_not_zero"
            )
        ]

    def __str__(self) -> str:
        """Describe the correction by change and variant."""
        return f"{self.quantity:+} {self.variant}"


class Order(models.Model):
    """What a user ordered in one go."""

    class Status(models.TextChoices):
        # The user can still cancel.
        PLACED = "placed", _("Placed")
        IN_PROGRESS = "in_progress", _("In progress")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Order cancelled")

    # Goods are still to be handed over.
    OPEN = [Status.PLACED, Status.IN_PROGRESS]

    # Orders are accounting records, so their user cannot be deleted for good.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="shop_orders",
        verbose_name=_("User"),
    )
    status = models.CharField(
        max_length=20,
        choices=Status,
        default=Status.PLACED,
        verbose_name=_("Status"),
    )
    remark = models.CharField(max_length=500, blank=True, verbose_name=_("Remark"))
    cancel_reason = models.CharField(
        max_length=200, blank=True, verbose_name=_("Reason of cancelling")
    )
    # Whether the user was told that the order can be collected.
    ready_sent = models.BooleanField(default=False, editable=False)
    # Where the user collects the goods; may not be chosen yet.
    event = models.ForeignKey(
        "competition.Event",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="shop_orders",
        verbose_name=_("Collection event"),
    )
    # Chosen by the client, so that sending an order twice places it once.
    key = models.UUIDField(editable=False)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-pk"]
        verbose_name = _("Order")
        verbose_name_plural = _("Orders")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "key"], name="shop_order_placed_once"
            )
        ]

    def __str__(self) -> str:
        """Describe the order by its number."""
        return f"#{self.pk}"


class OrderLine(models.Model):
    """
    Some pieces of one size in an order. The name, size, price and VAT rate
    stay as they were when ordered.
    """

    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="lines", verbose_name=_("Order")
    )
    variant = models.ForeignKey(
        Variant,
        on_delete=models.PROTECT,
        related_name="order_lines",
        verbose_name=_("Variant"),
    )
    name = models.CharField(max_length=100, verbose_name=_("Name"))
    name_de = models.CharField(
        max_length=100, blank=True, verbose_name=_("Name (German)")
    )
    name_fr = models.CharField(
        max_length=100, blank=True, verbose_name=_("Name (French)")
    )
    size = models.CharField(max_length=20, blank=True, verbose_name=_("Size"))
    price = models.DecimalField(
        max_digits=8, decimal_places=2, verbose_name=_("Price (CHF)")
    )
    vat_percent = models.DecimalField(
        max_digits=4, decimal_places=2, verbose_name=_("Rate (%)")
    )
    personalisation = models.CharField(
        max_length=MAX_PERSONALISATION_LENGTH,
        blank=True,
        verbose_name=_("Personalisation"),
    )
    quantity = models.PositiveSmallIntegerField(verbose_name=_("Quantity"))
    cancelled = models.PositiveSmallIntegerField(default=0, verbose_name=_("Cancelled"))
    handed_over = models.PositiveSmallIntegerField(
        default=0, verbose_name=_("Handed over")
    )
    # The pieces at hand for this line, not yet handed over.
    reserved = models.PositiveSmallIntegerField(default=0, verbose_name=_("Reserved"))

    class Meta:
        ordering = ["pk"]
        verbose_name = _("Order line")
        verbose_name_plural = _("Order lines")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="shop_order_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    quantity__gte=models.F("cancelled") + models.F("handed_over")
                ),
                name="shop_pieces_within_quantity",
            ),
        ]

    def __str__(self) -> str:
        """Describe the line by quantity, name and size."""
        size = f" ({self.size})" if self.size else ""
        return f"{self.quantity} x {self.name}{size}"

    @property
    def remaining(self) -> int:
        """The pieces that are not cancelled."""
        return self.quantity - self.cancelled

    @property
    def outstanding(self) -> int:
        """The pieces still to hand over."""
        return self.remaining - self.handed_over


class Invoice(models.Model):
    """
    What is to be invoiced of an order, from when the shop started it, and
    what was. An order cancelled from then on leaves an amount to credit.
    """

    # Invoices are accounting records, so their order cannot be deleted.
    order = models.OneToOneField(
        Order,
        on_delete=models.PROTECT,
        related_name="invoice",
        verbose_name=_("Order"),
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        verbose_name=_("Invoiced (CHF)"),
    )
    # The number of the latest invoice or credit note, in the bookkeeping.
    reference = models.CharField(
        max_length=50, blank=True, verbose_name=_("Invoice number")
    )
    invoiced = models.DateTimeField(
        null=True, blank=True, verbose_name=_("Invoiced on")
    )
    # Why the invoicing tool did not get the invoice, if it was tried.
    send_error = models.CharField(max_length=200, blank=True, editable=False)

    class Step(models.TextChoices):
        # How far the invoice got in Cycle Invoice (see shop.tasks).
        CREATING = "creating", _("Being created")
        DRAFT = "draft", _("Draft")
        CONFIRMED = "confirmed", _("Confirmed")
        SENT = "sent", _("Sent")
        CANCELLED = "cancelled", _("Cancelled")

    step = models.CharField(max_length=10, choices=Step, blank=True, editable=False)
    external_id = models.UUIDField(null=True, blank=True, editable=False)
    contact = models.UUIDField(null=True, blank=True, editable=False)
    # Why it was not passed on, as a code, and the HTTP status if there was one.
    send_error = models.CharField(max_length=20, blank=True, editable=False)
    send_status = models.PositiveSmallIntegerField(
        null=True, blank=True, editable=False
    )
    # Whether a contact was added to the tool for it.
    new_contact = models.BooleanField(default=False, editable=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order_id"]
        verbose_name = _("Invoice")
        verbose_name_plural = _("Invoices")

    def __str__(self) -> str:
        """Describe the invoice by its order."""
        return str(self.order)


class CollectionPoint(models.Model):
    """An event at which orders can be collected."""

    event = models.OneToOneField(
        "competition.Event",
        on_delete=models.CASCADE,
        related_name="shop_collection",
        verbose_name=_("Event"),
    )
    order_until = models.DateField(
        null=True, blank=True, verbose_name=_("Last day to choose it")
    )

    class Meta:
        verbose_name = _("Collection event")
        verbose_name_plural = _("Collection events")

    def __str__(self) -> str:
        """Describe the point by its event."""
        return str(self.event)
