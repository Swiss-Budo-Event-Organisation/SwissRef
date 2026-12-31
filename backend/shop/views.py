"""
The catalogue of the shop and the orders. One set of endpoints for those who
browse the catalogue and those who keep it: what a user gets and may do follows
from the permissions.
"""

import csv
import logging
from typing import Any

from django.db.models import F
from django.db.models import ProtectedError
from django.db.models import QuerySet
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import generics
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from competition.models import Event
from helper.spreadsheet import csv_text
from shop.collection import open_points
from shop.collection import packing_list
from shop.collection import render_pdf
from shop.collection import render_xlsx
from shop.cycle_invoice import CycleInvoiceError
from shop.cycle_invoice import connected
from shop.cycle_invoice import contacts_named
from shop.cycle_invoice import products
from shop.invoicing import invoices
from shop.invoicing import mark_invoiced
from shop.invoicing import pass_on
from shop.invoicing import render_xlsx as render_invoices
from shop.models import Category
from shop.models import CollectionPoint
from shop.models import Delivery
from shop.models import Invoice
from shop.models import Item
from shop.models import Order
from shop.models import OrderLine
from shop.models import StockCorrection
from shop.models import Variant
from shop.models import VatRate
from shop.orders import set_event
from shop.orders import start
from shop.permissions import CataloguePermissions
from shop.serializers import CancelOrderSerializer
from shop.serializers import CategorySerializer
from shop.serializers import CollectionEventSerializer
from shop.serializers import CollectionPointSerializer
from shop.serializers import ContactChoiceSerializer
from shop.serializers import DeliverySerializer
from shop.serializers import HandOverSerializer
from shop.serializers import InvoiceSerializer
from shop.serializers import ItemSerializer
from shop.serializers import MadeToOrderSerializer
from shop.serializers import ManagedOrderSerializer
from shop.serializers import MarkInvoicedSerializer
from shop.serializers import NewOrderSerializer
from shop.serializers import OrderEventSerializer
from shop.serializers import OrderSerializer
from shop.serializers import ShopCancelSerializer
from shop.serializers import StockBulkSerializer
from shop.serializers import StockCorrectionSerializer
from shop.serializers import StockSerializer
from shop.serializers import VatRateSerializer
from shop.tasks import candidates
from shop.tasks import create_contact
from shop.tasks import remember_contact
from shop.tasks import set_contact

logger = logging.getLogger(__name__)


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


class ItemPagination(PageNumberPagination):
    """Pages of the items as the shop lists them; without `page`, all at once."""

    page_size = 20

    def paginate_queryset(
        self, queryset: QuerySet, request: Request, view: APIView | None = None
    ) -> list | None:
        """Give a page only when one is asked for.

        Args:
            queryset: The items.
            request: The request.
            view: The view listing them.

        Returns:
            The page, or None to list everything.
        """
        if self.page_query_param not in request.query_params:
            return None
        return super().paginate_queryset(queryset, request, view)


class ItemListView(generics.ListCreateAPIView):
    """
    The items by name. With `?page=` they are those of the shop, in pages and
    without the hidden ones, also for those who keep the catalogue.
    """

    queryset = Item.objects.select_related("vat_rate").prefetch_related("variants")
    serializer_class = ItemSerializer
    permission_classes = [CataloguePermissions]
    pagination_class = ItemPagination

    def get_queryset(self) -> QuerySet:
        """Leave out hidden items in the shop and for those who cannot change."""
        # By id as well, so that no page repeats or skips an item.
        items = super().get_queryset().order_by("name", "pk")
        shop = "page" in self.request.query_params
        if not shop and self.request.user.has_perm("shop.change_item"):
            return items
        return items.exclude(state=Item.State.HIDDEN)


class ItemDetailView(generics.UpdateAPIView, generics.DestroyAPIView):
    queryset = Item.objects.select_related("vat_rate").prefetch_related("variants")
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


class StockBulkPermissions(StockPermissions):
    """Changing several sizes changes them, though it is sent as POST."""

    perms_map = {
        **StockPermissions.perms_map,
        "POST": ["shop.change_variant"],
    }


class StockBulkView(generics.GenericAPIView):
    queryset = Variant.objects.all()
    serializer_class = StockBulkSerializer
    permission_classes = [StockBulkPermissions]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Set the minimum or expected date of several sizes at once."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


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


class ManageOrderPermissions(CataloguePermissions):
    """Processing orders, anyone's, needs the permission to change orders."""

    perms_map = {
        **CataloguePermissions.perms_map,
        "GET": ["shop.change_order"],
        "HEAD": ["shop.change_order"],
        "POST": ["shop.change_order"],
    }


# How many of the latest closed orders are listed.
CLOSED = 50


class ManageOrderListView(generics.ListAPIView):
    """
    All orders, for those who process them: the open ones, oldest first, or
    with ?status= the latest completed or cancelled ones; with ?event= only
    those collected there.
    """

    queryset = Order.objects.select_related(
        "user", "event__shop_collection"
    ).prefetch_related("lines")
    serializer_class = ManagedOrderSerializer
    permission_classes = [ManageOrderPermissions]

    def get_queryset(self) -> QuerySet:
        """Give the orders of the status asked for."""
        orders = super().get_queryset()
        event = self.request.query_params.get("event", "")
        if event.isdecimal():
            orders = orders.filter(event_id=event)
        status_asked = self.request.query_params.get("status")
        if status_asked in (Order.Status.COMPLETED, Order.Status.CANCELLED):
            return orders.filter(status=status_asked)[:CLOSED]
        return orders.filter(status__in=Order.OPEN).order_by("pk")


class _OrderActionView(generics.GenericAPIView):
    queryset = Order.objects.select_related(
        "user", "event__shop_collection"
    ).prefetch_related("lines")
    serializer_class = ManagedOrderSerializer
    permission_classes = [ManageOrderPermissions]

    def act(self, order: Order, request: Request) -> None:
        """Do what the endpoint is for.

        Args:
            order: The order.
            request: The request.
        """
        raise NotImplementedError

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Act and answer with the order as it is now."""
        order = self.get_object()
        self.act(order, request)
        return Response(self.get_serializer(self.get_queryset().get(pk=order.pk)).data)


class OrderStartView(_OrderActionView):
    def act(self, order: Order, request: Request) -> None:
        """Start the order.

        Args:
            order: The order.
            request: The request.
        """
        start(order)


class OrderHandOverView(_OrderActionView):
    def act(self, order: Order, request: Request) -> None:
        """Record what is handed over.

        Args:
            order: The order.
            request: The request.
        """
        serializer = HandOverSerializer(order, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()


class ShopOrderCancelView(_OrderActionView):
    def act(self, order: Order, request: Request) -> None:
        """Cancel for the reason given.

        Args:
            order: The order.
            request: The request.
        """
        serializer = ShopCancelSerializer(order, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()


class ShopOrderEventView(_OrderActionView):
    def act(self, order: Order, request: Request) -> None:
        """Move the order to another collection event.

        Args:
            order: The order.
            request: The request.
        """
        serializer = OrderEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        set_event(order, serializer.validated_data["event"], by_shop=True)


class CollectionPointPermissions(CataloguePermissions):
    """Marking events: seeing and changing the mark need their permissions."""

    perms_map = {
        **CataloguePermissions.perms_map,
        "PUT": [
            "shop.add_collectionpoint",
            "shop.change_collectionpoint",
        ],
    }


class CollectionEventListView(generics.ListAPIView):
    """
    The collection events that can be chosen; with ?all=1, for those who
    process orders, every marked one, also past ones.
    """

    queryset = Order.objects.all()
    serializer_class = CollectionEventSerializer
    permission_classes = [CataloguePermissions]

    def get_queryset(self) -> QuerySet:
        """Give the events asked for."""
        if self.request.query_params.get("all") and self.request.user.has_perm(
            "shop.change_order"
        ):
            return (
                CollectionPoint.objects.exclude(event__status=Event.Status.DELETED)
                .select_related("event")
                .order_by("-event__start", "pk")
            )
        return open_points()


class CollectionPointView(generics.GenericAPIView):
    """Whether an event is a collection event: read, mark (PUT) and unmark."""

    queryset = CollectionPoint.objects.all()
    serializer_class = CollectionPointSerializer
    permission_classes = [CollectionPointPermissions]

    def _event(self) -> Event:
        return get_object_or_404(
            Event.objects.exclude(status=Event.Status.DELETED), pk=self.kwargs["pk"]
        )

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Answer with the mark, or null for an event without one."""
        point = self.get_queryset().filter(event=self._event()).first()
        return Response({"point": point and self.get_serializer(point).data})

    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Mark the event, or change its last day."""
        event = self._event()
        point = self.get_queryset().filter(event=event).first()
        serializer = self.get_serializer(point, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(event=event)
        return Response({"point": serializer.data})

    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Unmark the event; orders for it count as without one."""
        point = get_object_or_404(self.get_queryset(), event=self._event())
        point.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PackingListView(generics.GenericAPIView):
    """What to take to an event, as PDF or, with ?as=xlsx, as spreadsheet."""

    queryset = Order.objects.all()
    permission_classes = [ManageOrderPermissions]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> HttpResponse:
        """Write the list."""
        event = get_object_or_404(
            Event.objects.exclude(status=Event.Status.DELETED), pk=kwargs["pk"]
        )
        listing = packing_list(event)
        if request.query_params.get("as") == "xlsx":
            kind, content = "xlsx", render_xlsx(listing)
            content_type = (
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        else:
            kind, content = "pdf", render_pdf(listing)
            content_type = "application/pdf"
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = (
            f'attachment; filename="packing-list-{event.pk}.{kind}"'
        )
        return response


def _made_to_order() -> QuerySet:
    """Give the lines that wait for goods to be made for them."""
    return OrderLine.objects.filter(
        variant__item__made_to_order=True,
        order__status__in=Order.OPEN,
        quantity__gt=F("cancelled") + F("handed_over") + F("reserved"),
    ).order_by("name", "size", "order_id")


class MadeToOrderListView(generics.ListAPIView):
    queryset = OrderLine.objects.all()
    serializer_class = MadeToOrderSerializer
    permission_classes = [StockPermissions]

    def get_queryset(self) -> QuerySet:
        """Give the waiting lines."""
        return _made_to_order()


class MadeToOrderExportView(generics.GenericAPIView):
    """The waiting made-to-order lines as CSV, to order them from a supplier."""

    queryset = OrderLine.objects.all()
    permission_classes = [StockPermissions]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> HttpResponse:
        """Write one row for each line."""
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="made-to-order.csv"'
        # For spreadsheet programs to read it as UTF-8.
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(
            [_("Item"), _("Size"), _("Personalisation"), _("Quantity"), _("Order")]
        )
        for line in _made_to_order():
            writer.writerow(
                [
                    csv_text(line.name),
                    csv_text(line.size),
                    csv_text(line.personalisation),
                    line.outstanding - line.reserved,
                    line.order_id,
                ]
            )
        return response


def _own_orders(request: Request) -> QuerySet:
    """Give the orders of the user, with their lines."""
    return (
        Order.objects.filter(user=request.user)
        .select_related("event__shop_collection")
        .prefetch_related("lines")
    )


class OrderPagination(PageNumberPagination):
    """Pages of one's orders, so that a long history loads in parts."""

    page_size = 20


class OrderListView(generics.ListCreateAPIView):
    """The orders of the user, the latest first and in pages, and placing one."""

    queryset = Order.objects.all()
    serializer_class = OrderSerializer
    permission_classes = [CataloguePermissions]
    pagination_class = OrderPagination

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


class OrderEventView(OrderCancelView):
    """Choose where one's own order is collected, while it is placed."""

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Change the event and answer with the order as it is now."""
        order = self.get_object()
        serializer = OrderEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        set_event(order, serializer.validated_data["event"])
        return Response(self.get_serializer(self.get_queryset().get(pk=order.pk)).data)


class InvoicePermissions(CataloguePermissions):
    """Marking invoices changes them, though it is sent as POST."""

    perms_map = {
        **CataloguePermissions.perms_map,
        "POST": ["shop.change_invoice"],
    }


class ItemChangePermissions(CataloguePermissions):
    """Only for those who may change items."""

    perms_map = {
        **CataloguePermissions.perms_map,
        "GET": ["shop.change_item"],
    }


class ContactPermissions(InvoicePermissions):
    """Seeing the contacts that could be a user is for those who invoice."""

    perms_map = {
        **InvoicePermissions.perms_map,
        "GET": ["shop.change_invoice"],
    }


class InvoiceListView(generics.ListAPIView):
    """What is to be invoiced or credited, or with ?all=1 the latest orders."""

    queryset = Invoice.objects.all()
    serializer_class = InvoiceSerializer
    permission_classes = [InvoicePermissions]

    def get_queryset(self) -> QuerySet:
        """Give the open invoices, or the latest of all."""
        if self.request.query_params.get("all"):
            return invoices(False).order_by("-order_id")[:LATEST]
        return invoices(True)


class MarkInvoicedView(generics.GenericAPIView):
    queryset = Invoice.objects.all()
    serializer_class = MarkInvoicedSerializer
    permission_classes = [InvoicePermissions]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Record that the orders were invoiced up to the totals seen."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mark_invoiced(serializer.validated_data["invoices"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class SendInvoiceView(generics.GenericAPIView):
    queryset = Invoice.objects.all()
    permission_classes = [InvoicePermissions]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Approve the invoice: have Cycle Invoice confirm and send it."""
        invoice = self.get_object()
        if not connected():
            raise ValidationError({"detail": _("Cycle Invoice is not connected.")})
        pass_on(invoice.pk, approved=True)
        return Response(status=status.HTTP_202_ACCEPTED)


class InvoiceContactView(generics.GenericAPIView):
    """Choose the contact of Cycle Invoice where it is not certain."""

    queryset = Invoice.objects.select_related(
        "order__user__account", "order__user__referee__address"
    )
    serializer_class = ContactChoiceSerializer
    permission_classes = [ContactPermissions]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Give the contacts that could be the user."""
        found = self._candidates(self.get_object())
        if isinstance(found, Response):
            return found
        fields = ["id", "first_name", "last_name", "email", "city"]
        contacts = [
            {name: contact.get(name, "") for name in fields} for contact in found
        ]
        return Response({"contacts": contacts})

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Take the contact chosen, or a new one, and go on with the invoice."""
        invoice = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        chosen = serializer.validated_data["contact"]
        found = self._candidates(invoice)
        if isinstance(found, Response):
            return found
        if chosen is None:
            try:
                contact = create_contact(invoice.order.user)
            except CycleInvoiceError as error:
                return self._failed(error)
        else:
            contact = str(chosen)
            if contact not in [c["id"] for c in found]:
                raise ValidationError({"detail": _("This contact does not fit.")})
        remember_contact(invoice, contact, chosen is None)
        pass_on(invoice.pk)
        return Response(status=status.HTTP_202_ACCEPTED)

    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Set the contact by its ID, or clear it; no connection is needed.

        It applies to invoices passed on from now on.
        """
        invoice = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contact = serializer.validated_data["contact"]
        set_contact(invoice.order.user, str(contact) if contact else None)
        if not invoice.step:
            # What went wrong about the contact no longer holds.
            Invoice.objects.filter(pk=invoice.pk).update(
                new_contact=False, send_error="", send_status=None
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _candidates(self, invoice: Invoice) -> list[dict] | Response:
        """The contacts to choose from, or the answer if there is no choosing."""
        if not connected() or invoice.step:
            raise ValidationError({"detail": _("There is no contact to choose.")})
        try:
            return candidates(invoice.order.user)[1]
        except CycleInvoiceError as error:
            return self._failed(error)

    def _failed(self, error: CycleInvoiceError) -> Response:
        """Say that the tool did not answer, without details."""
        logger.warning("Contacts of Cycle Invoice: %s", error)
        return Response(
            {"detail": _("Cycle Invoice could not be reached.")},
            status=status.HTTP_502_BAD_GATEWAY,
        )


class CycleContactsView(generics.GenericAPIView):
    """Search the contacts of Cycle Invoice by last name, to set one."""

    queryset = Invoice.objects.all()
    permission_classes = [ContactPermissions]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Give the contacts whose last name contains ?search=."""
        term = request.query_params.get("search", "").strip()[:100]
        if not connected() or not term:
            return Response({"connected": connected(), "results": []})
        try:
            found = contacts_named(term)
        except CycleInvoiceError as error:
            logger.warning("Searching Cycle Invoice failed: %s", error)
            return Response(
                {"detail": _("Cycle Invoice could not be reached.")},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        fields = ["id", "first_name", "last_name", "email", "city"]
        results = [{name: c.get(name, "") for name in fields} for c in found]
        return Response({"connected": True, "results": results})


class CycleProductsView(generics.GenericAPIView):
    """Search the products of Cycle Invoice, to link them to items."""

    queryset = Item.objects.all()
    permission_classes = [ItemChangePermissions]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Give the products whose name contains ?search=."""
        term = request.query_params.get("search", "").strip()[:100]
        if not connected() or not term:
            return Response({"connected": connected(), "results": []})
        try:
            found = products(term)
        except CycleInvoiceError as error:
            logger.warning("Searching Cycle Invoice failed: %s", error)
            return Response(
                {"detail": _("Cycle Invoice could not be reached.")},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        fields = ["id", "name", "description", "price"]
        results = [{name: product.get(name) for name in fields} for product in found]
        return Response({"connected": True, "results": results})


class InvoiceExportView(generics.GenericAPIView):
    """What is to be invoiced or credited, as spreadsheet."""

    queryset = Invoice.objects.all()
    permission_classes = [InvoicePermissions]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> HttpResponse:
        """Write the open invoices."""
        response = HttpResponse(
            render_invoices([x for x in invoices(True) if x.total != x.amount]),
            content_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
        )
        response["Content-Disposition"] = (
            f'attachment; filename="invoices-{timezone.localdate():%Y-%m-%d}.xlsx"'
        )
        return response
