from typing import Any

from django import forms
from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from shop.models import Category
from shop.models import Item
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


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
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
