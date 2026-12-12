from django.urls import path

from .receipt_shares import PublicReceiptView, ReceiptShareView
from .invoices import ConfirmInvoiceView, InvoiceDetailView, InvoiceListView
from .receipts import ReceiptDetailView, ReceiptListView
from .scanner import (
    ScannerClaimView,
    ScannerDisconnectView,
    ScannerEventView,
    ScannerHeartbeatView,
    ScannerPairingCreateView,
    ScannerPairingDetailView,
)
from .stocktaking import StocktakeSnapshotView, StocktakeView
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
    path("shops/<int:shop_id>/invoices/", InvoiceListView.as_view(), name="invoice-list"),
    path("shops/<int:shop_id>/invoices/<int:pk>/", InvoiceDetailView.as_view(), name="invoice-detail"),
    path("shops/<int:shop_id>/invoices/<int:pk>/confirm/", ConfirmInvoiceView.as_view(), name="invoice-confirm"),
    path("scanner/pairings/", ScannerPairingCreateView.as_view(), name="scanner-pairing-create"),
    path("scanner/pairings/<uuid:pairing_id>/", ScannerPairingDetailView.as_view(), name="scanner-pairing-detail"),
    path("scanner/pairings/<uuid:pairing_id>/claim/", ScannerClaimView.as_view(), name="scanner-claim"),
    path("scanner/pairings/<uuid:pairing_id>/heartbeat/", ScannerHeartbeatView.as_view(), name="scanner-heartbeat"),
    path("scanner/pairings/<uuid:pairing_id>/disconnect/", ScannerDisconnectView.as_view(), name="scanner-disconnect"),
    path("scanner/pairings/<uuid:pairing_id>/events/", ScannerEventView.as_view(), name="scanner-event"),
    path(
        "sales/import/",
        SaleCSVImportView.as_view(),
        name="sale-csv-import",
    ),
    path("shops/<int:shop_id>/stocktakes/", StocktakeView.as_view(), name="stocktake-list"),
    path("inventory/<int:pk>/stocktake-snapshot/", StocktakeSnapshotView.as_view(), name="stocktake-snapshot"),
    path("shops/", ShopListView.as_view(), name="shop-list"),
    path("shops/<int:pk>/", ShopDetailView.as_view(), name="shop-detail"),
    path("products/", ProductListView.as_view(), name="product-list"),
    path("products/<int:pk>/", ProductDetailView.as_view(), name="product-detail"),
    path("products/barcode/", ProductBarcodeLookupView.as_view(), name="product-barcode"),
    path("receipts/public/", PublicReceiptView.as_view(), name="public-receipt"),
    path("receipts/<int:pk>/share/", ReceiptShareView.as_view(), name="receipt-share"),
    path("receipts/", ReceiptListView.as_view(), name="receipt-list"),
    path("receipts/<int:pk>/", ReceiptDetailView.as_view(), name="receipt-detail"),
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
