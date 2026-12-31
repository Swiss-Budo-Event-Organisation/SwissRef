from typing import Any

from django import forms
from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from shop.models import Category
from shop.models import Invoice
from shop.models import Item
from shop.models import Order
from shop.models import OrderLine
from shop.models import Variant
from shop.models import VatRate


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "parent", "name_de", "name_fr"]
    list_select_related = ["parent"]
    search_fields = ["name", "name_de", "name_fr"]


@admin.register(VatRate)
class VatRateAdmin(admin.ModelAdmin):
    list_display = ["name", "rate", "is_default"]


class VariantFormSet(forms.BaseInlineFormSet):
    def clean(self) -> None:
        """Allow sizes or one variant without a size, not both.

        Raises:
            ValidationError: If a variant without a size stands beside others.
        """
        super().clean()
        if any(self.errors):
            return
        sizes = [
            form.cleaned_data.get("size", "")
            for form in self.forms
            if form.cleaned_data and not form.cleaned_data.get("DELETE")
        ]
        if len(sizes) > 1 and "" in sizes:
            raise forms.ValidationError(
                _("Give every variant a size, or keep a single one without a size.")
            )


class VariantInline(admin.TabularInline):
    model = Variant
    formset = VariantFormSet
    extra = 0
    fields = ["size", "position", "active", "on_hand", "minimum", "expected_on"]
    # Booked through deliveries and corrections only.
    readonly_fields = ["on_hand"]

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        """Load the item with the variants, which are named after it.

        Args:
            request: The current request.

        Returns:
            The variants.
        """
        return super().get_queryset(request).select_related("item")


class ItemAdminForm(forms.ModelForm):
    def clean_state(self) -> str:
        """Keep "out of stock" to what the stock sets.

        Returns:
            The state.

        Raises:
            ValidationError: If it is chosen by hand.
        """
        state = self.cleaned_data["state"]
        if state == Item.State.OUT_OF_STOCK and self.initial.get("state") != state:
            raise forms.ValidationError(_("This follows from the stock."))
        return state


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    form = ItemAdminForm
    list_display = ["name", "category", "price", "vat_rate", "state"]
    list_filter = ["state", "category"]
    list_select_related = ["category", "vat_rate"]
    search_fields = ["name", "name_de", "name_fr"]
    inlines = [VariantInline]

    def save_related(
        self, request: HttpRequest, form: forms.ModelForm, formsets: Any, change: bool
    ) -> None:
        """Save the variants; an item left without one gets one without a size.

        Args:
            request: The current request.
            form: The form of the item.
            formsets: The formsets of the variants.
            change: Whether the item existed before.
        """
        super().save_related(request, form, formsets, change)
        if not form.instance.variants.exists():
            Variant.objects.create(item=form.instance)


class OrderLineInline(admin.TabularInline):
    model = OrderLine
    extra = 0
    fields = [
        "name",
        "size",
        "personalisation",
        "price",
        "quantity",
        "cancelled",
        "handed_over",
        "reserved",
    ]

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        """Load the order with the lines.

        Args:
            request: The current request.

        Returns:
            The lines.
        """
        return super().get_queryset(request).select_related("order")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """
    To look orders up only: changing them here would leave the reserved stock
    behind.
    """

    list_display = ["pk", "user", "status", "event", "created"]
    list_filter = ["status"]
    list_select_related = ["user", "event"]
    inlines = [OrderLineInline]

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Orders are placed in the shop."""
        return False

    def has_change_permission(
        self, request: HttpRequest, obj: Order | None = None
    ) -> bool:
        """See the class."""
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: Order | None = None
    ) -> bool:
        """See the class."""
        return False


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    """Correct what was marked as invoiced by mistake."""

    list_display = ["order", "amount", "reference", "invoiced"]
    search_fields = ["order__pk", "reference"]
    readonly_fields = ["order", "created"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Invoices come with the orders the shop starts."""
        return False
