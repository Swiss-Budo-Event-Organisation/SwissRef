from django.urls import path

from shop import views

urlpatterns = [
    path("shop/categories/", views.CategoryListView.as_view(), name="shop-categories"),
    path(
        "shop/categories/<int:pk>/",
        views.CategoryDetailView.as_view(),
        name="shop-category",
    ),
    path("shop/items/", views.ItemListView.as_view(), name="shop-items"),
    path("shop/items/<int:pk>/", views.ItemDetailView.as_view(), name="shop-item"),
    path("shop/vat-rates/", views.VatRateListView.as_view(), name="shop-vat-rates"),
    path("shop/orders/", views.OrderListView.as_view(), name="shop-orders"),
    path(
        "shop/orders/<int:pk>/cancel/",
        views.OrderCancelView.as_view(),
        name="shop-order-cancel",
    ),
    path(
        "shop/manage/orders/",
        views.ManageOrderListView.as_view(),
        name="shop-manage-orders",
    ),
    path(
        "shop/manage/orders/<int:pk>/start/",
        views.OrderStartView.as_view(),
        name="shop-order-start",
    ),
    path(
        "shop/manage/orders/<int:pk>/handover/",
        views.OrderHandOverView.as_view(),
        name="shop-order-handover",
    ),
    path(
        "shop/manage/orders/<int:pk>/cancel/",
        views.ShopOrderCancelView.as_view(),
        name="shop-order-shop-cancel",
    ),
    path(
        "shop/made-to-order/",
        views.MadeToOrderListView.as_view(),
        name="shop-made-to-order",
    ),
    path(
        "shop/made-to-order/csv/",
        views.MadeToOrderExportView.as_view(),
        name="shop-made-to-order-csv",
    ),
    path(
        "shop/orders/<int:pk>/event/",
        views.OrderEventView.as_view(),
        name="shop-order-event",
    ),
    path(
        "shop/manage/orders/<int:pk>/event/",
        views.ShopOrderEventView.as_view(),
        name="shop-order-shop-event",
    ),
    path(
        "shop/collection-events/",
        views.CollectionEventListView.as_view(),
        name="shop-collection-events",
    ),
    path(
        "shop/events/<int:pk>/collection/",
        views.CollectionPointView.as_view(),
        name="shop-collection",
    ),
    path(
        "shop/events/<int:pk>/packing-list/",
        views.PackingListView.as_view(),
        name="shop-packing-list",
    ),
    path("shop/invoices/", views.InvoiceListView.as_view(), name="shop-invoices"),
    path(
        "shop/invoices/mark/",
        views.MarkInvoicedView.as_view(),
        name="shop-invoices-mark",
    ),
    path(
        "shop/invoices/<int:pk>/send/",
        views.SendInvoiceView.as_view(),
        name="shop-invoices-send",
    ),
    path(
        "shop/invoices/<int:pk>/contact/",
        views.InvoiceContactView.as_view(),
        name="shop-invoices-contact",
    ),
    path(
        "shop/cycle-invoice/contacts/",
        views.CycleContactsView.as_view(),
        name="shop-cycle-contacts",
    ),
    path(
        "shop/cycle-invoice/products/",
        views.CycleProductsView.as_view(),
        name="shop-cycle-products",
    ),
    path(
        "shop/invoices/export/",
        views.InvoiceExportView.as_view(),
        name="shop-invoices-export",
    ),
    path("shop/stock/", views.StockListView.as_view(), name="shop-stock"),
    path(
        "shop/stock/<int:pk>/", views.StockDetailView.as_view(), name="shop-stock-size"
    ),
    path("shop/stock/bulk/", views.StockBulkView.as_view(), name="shop-stock-bulk"),
    path("shop/deliveries/", views.DeliveryListView.as_view(), name="shop-deliveries"),
    path(
        "shop/corrections/",
        views.CorrectionListView.as_view(),
        name="shop-corrections",
    ),
]
