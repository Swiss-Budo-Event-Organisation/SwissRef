"""
The catalogue of the shop. One set of endpoints for those who browse it and
those who keep it: what a user gets and may do follows from the permissions.
"""

from django.db.models import ProtectedError
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from rest_framework import generics
from rest_framework.exceptions import ValidationError

from shop.models import Category
from shop.models import Item
from shop.models import VatRate
from shop.permissions import CataloguePermissions
from shop.serializers import CategorySerializer
from shop.serializers import ItemSerializer
from shop.serializers import VatRateSerializer


class CategoryListView(generics.ListCreateAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [CataloguePermissions]


class CategoryDetailView(generics.UpdateAPIView, generics.DestroyAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [CataloguePermissions]
    http_method_names = ["put", "delete", "options"]

    def perform_destroy(self, instance: Category) -> None:
        """Delete the category unless items are in it.

        The categories below it move to the top.

        Args:
            instance: The category.

        Raises:
            ValidationError: If items are in the category.
        """
        try:
            instance.delete()
        except ProtectedError as error:
            raise ValidationError(
                {"detail": _("Items are still in this category.")}
            ) from error


class ItemListView(generics.ListCreateAPIView):
    queryset = Item.objects.prefetch_related("variants")
    serializer_class = ItemSerializer
    permission_classes = [CataloguePermissions]

    def get_queryset(self) -> QuerySet:
        """Leave out hidden items for those who cannot change items."""
        items = super().get_queryset()
        if self.request.user.has_perm("shop.change_item"):
            return items
        return items.exclude(state=Item.State.HIDDEN)


class ItemDetailView(generics.UpdateAPIView, generics.DestroyAPIView):
    queryset = Item.objects.prefetch_related("variants")
    serializer_class = ItemSerializer
    permission_classes = [CataloguePermissions]
    http_method_names = ["put", "delete", "options"]


class VatRateListView(generics.ListAPIView):
    queryset = VatRate.objects.all()
    serializer_class = VatRateSerializer
    permission_classes = [CataloguePermissions]
