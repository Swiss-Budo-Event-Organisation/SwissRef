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
]
