from django.urls import path

from .views import (
    ShopListView,
    ShopDetailView,
    ProductListView,
    ProductDetailView,
    ProductBarcodeLookupView,
    SaleListView,
    SaleCSVImportView,
    SaleDetailView,
    SaleItemListView,
    SaleItemDetailView,
    AnalyticsSummaryView,
    BusinessStoryView,
    InventoryListView,
    InventoryDetailView,
    StockInitializeView,
    StockRestockView,
    InventoryMovementListView,
)

urlpatterns = [
    path(
        "sales/import/",
        SaleCSVImportView.as_view(),
        name="sale-csv-import",
    ),
    path("shops/", ShopListView.as_view(), name="shop-list"),
    path("shops/<int:pk>/", ShopDetailView.as_view(), name="shop-detail"),
    path("products/", ProductListView.as_view(), name="product-list"),
    path("products/<int:pk>/", ProductDetailView.as_view(), name="product-detail"),
    path("products/barcode/", ProductBarcodeLookupView.as_view(), name="product-barcode"),
    path("sales/", SaleListView.as_view(), name="sale-list"),
    path("sales/<int:pk>/", SaleDetailView.as_view(), name="sale-detail"),
    path("sale-items/", SaleItemListView.as_view(), name="saleitem-list"),
    path("sale-items/<int:pk>/", SaleItemDetailView.as_view(), name="saleitem-detail"),
    path(
        "analytics/summary/",
        AnalyticsSummaryView.as_view(),
        name="analytics-summary",
    ),
    # Provide a dedicated endpoint for business insights
    # without changing the existing analytics API.
    path(
        "analytics/stories/",
        BusinessStoryView.as_view(),
        name="business-stories",
    ),
    # Expose inventory balances separately from the
    # existing product API to preserve compatibility.
    path(
        "inventory/",
        InventoryListView.as_view(),
        name="inventory-list",
    ),
    path(
        "inventory/<int:pk>/",
        InventoryDetailView.as_view(),
        name="inventory-detail",
    ),
    # Separate opening stock from restocking because
    # they follow different business validation rules.
    path(
        "inventory/<int:pk>/initialize/",
        StockInitializeView.as_view(),
        name="inventory-initialize",
    ),
    path(
        "inventory/<int:pk>/restock/",
        StockRestockView.as_view(),
        name="inventory-restock",
    ),
    # Provide a traceable history of stock changes
    # without allowing movement records to be edited.
    path(
        "inventory/<int:pk>/movements/",
        InventoryMovementListView.as_view(),
        name="inventory-movements",
    ),
]
