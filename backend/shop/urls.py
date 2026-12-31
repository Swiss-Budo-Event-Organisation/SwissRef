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
    path("shop/stock/", views.StockListView.as_view(), name="shop-stock"),
    path(
        "shop/stock/<int:pk>/", views.StockDetailView.as_view(), name="shop-stock-size"
    ),
    path("shop/deliveries/", views.DeliveryListView.as_view(), name="shop-deliveries"),
    path(
        "shop/corrections/",
        views.CorrectionListView.as_view(),
        name="shop-corrections",
    ),
]
