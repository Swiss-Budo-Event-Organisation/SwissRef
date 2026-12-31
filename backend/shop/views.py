"""
The catalogue of the shop and the orders. One set of endpoints for those who
browse the catalogue and those who keep it: what a user gets and may do follows
from the permissions.
"""

from typing import Any

from django.db.models import ProtectedError
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from rest_framework import generics
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from shop.models import Category
from shop.models import Delivery
from shop.models import Item
from shop.models import Order
from shop.models import StockCorrection
from shop.models import Variant
from shop.models import VatRate
from shop.permissions import CataloguePermissions
from shop.serializers import CancelOrderSerializer
from shop.serializers import CategorySerializer
from shop.serializers import DeliverySerializer
from shop.serializers import ItemSerializer
from shop.serializers import NewOrderSerializer
from shop.serializers import OrderSerializer
from shop.serializers import StockCorrectionSerializer
from shop.serializers import StockSerializer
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

    def perform_destroy(self, instance: Item) -> None:
        """Delete the item unless stock of it was ever booked.

        Args:
            instance: The item.

        Raises:
            ValidationError: If there are bookings of it.
        """
        try:
            instance.delete()
        except ProtectedError as error:
            raise ValidationError(
                {"detail": _("An item with bookings cannot be deleted. Hide it.")}
            ) from error


class VatRateListView(generics.ListAPIView):
    queryset = VatRate.objects.all()
    serializer_class = VatRateSerializer
    permission_classes = [CataloguePermissions]


# How many of the latest deliveries and corrections are listed.
LATEST = 20


class StockPermissions(CataloguePermissions):
    """The stock is for those who book it: seeing it needs their permission."""

    perms_map = {
        **CataloguePermissions.perms_map,
        "GET": ["shop.view_delivery"],
        "HEAD": ["shop.view_delivery"],
    }


class StockListView(generics.ListAPIView):
    queryset = Variant.objects.filter(item__made_to_order=False).select_related("item")
    serializer_class = StockSerializer
    permission_classes = [StockPermissions]

    def get_queryset(self) -> QuerySet:
        """Order the sizes by item and position."""
        return super().get_queryset().order_by("item__name", "position", "pk")


class StockDetailView(generics.UpdateAPIView):
    queryset = Variant.objects.filter(item__made_to_order=False).select_related("item")
    serializer_class = StockSerializer
    permission_classes = [StockPermissions]
    http_method_names = ["patch", "options"]


class DeliveryListView(generics.ListCreateAPIView):
    queryset = Delivery.objects.prefetch_related("lines")
    serializer_class = DeliverySerializer
    permission_classes = [CataloguePermissions]

    def get_queryset(self) -> QuerySet:
        """Give the latest deliveries."""
        return super().get_queryset()[:LATEST]

    def perform_create(self, serializer: DeliverySerializer) -> None:
        """Book the delivery in the name of the user.

        Args:
            serializer: The checked delivery.
        """
        serializer.save(booked_by=self.request.user)


class CorrectionListView(generics.ListCreateAPIView):
    queryset = StockCorrection.objects.all()
    serializer_class = StockCorrectionSerializer
    permission_classes = [CataloguePermissions]

    def get_queryset(self) -> QuerySet:
        """Give the latest corrections."""
        return super().get_queryset()[:LATEST]

    def perform_create(self, serializer: StockCorrectionSerializer) -> None:
        """Book the correction in the name of the user.

        Args:
            serializer: The checked correction.
        """
        serializer.save(booked_by=self.request.user)


def _own_orders(request: Request) -> QuerySet:
    """Give the orders of the user, with their lines."""
    return Order.objects.filter(user=request.user).prefetch_related("lines")


class OrderListView(generics.ListCreateAPIView):
    """The orders of the user, and placing one."""

    queryset = Order.objects.all()
    serializer_class = OrderSerializer
    permission_classes = [CataloguePermissions]

    def get_queryset(self) -> QuerySet:
        """Give only the user's own orders."""
        return _own_orders(self.request)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Place an order and answer with it."""
        serializer = NewOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save(user=request.user)
        data = self.get_serializer(self.get_queryset().get(pk=order.pk)).data
        return Response(data, status=status.HTTP_201_CREATED)


class OrderCancelView(generics.GenericAPIView):
    """Cancel one's own order, or pieces of it, while it is placed."""

    queryset = Order.objects.all()
    serializer_class = OrderSerializer
    permission_classes = [CataloguePermissions]

    def get_queryset(self) -> QuerySet:
        """Give only the user's own orders."""
        return _own_orders(self.request)

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Cancel and answer with the order as it is now."""
        order = self.get_object()
        serializer = CancelOrderSerializer(order, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(self.get_serializer(self.get_queryset().get(pk=order.pk)).data)
