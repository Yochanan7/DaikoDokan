from django.urls import path
from .views import ShopListView, ProductListView, SaleListView, SaleItemListView

urlpatterns = [
    path("shops/", ShopListView.as_view(), name="shop-list"),
    path("products/", ProductListView.as_view(), name="product-list"),
    path("sales/", SaleListView.as_view(), name="sale-list"),
    path("sale-items/", SaleItemListView.as_view(), name="saleitem-list"),
]
