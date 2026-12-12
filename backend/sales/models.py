from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models
from django.conf import settings
from django.utils import timezone


class Shop(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shops"
    )

    name = models.CharField(max_length=150)
    address = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Product(models.Model):

    # Associate each product with its owning shop.
    shop = models.ForeignKey(
        Shop,
        on_delete=models.CASCADE,
        related_name="products",
    )

    name = models.CharField(max_length=150)
    # A blank category keeps retail-only items out of the quick-sale menu.
    menu_category = models.CharField(max_length=60, blank=True, default="")
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )
    barcode = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        default=None,
        db_collation="utf8mb4_bin",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    # Distinguish unknown inventory from zero stock.
    stock_quantity = models.PositiveIntegerField(
        null=True,
        blank=True,
        default=None,
    )

    # Identify when verified stock tracking began.
    stock_tracking_started_at = models.DateTimeField(
        null=True,
        blank=True,
        default=None,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "barcode"],
                name="unique_shop_product_barcode",
            ),
            # Preserve the original price constraint.
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="product_price_non_negative",
            ),
            # Prevent negative inventory quantities.
            models.CheckConstraint(
                condition=(
                    models.Q(stock_quantity__isnull=True)
                    | models.Q(stock_quantity__gte=0)
                ),
                name="product_stock_non_negative",
            ),
            # Require stock and activation time
            # to be established together.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        stock_quantity__isnull=True,
                        stock_tracking_started_at__isnull=True,
                    )
                    | models.Q(
                        stock_quantity__isnull=False,
                        stock_tracking_started_at__isnull=False,
                    )
                ),
                name="product_stock_tracking_consistent",
            ),
        ]

    def save(self, *args, **kwargs):
        self.barcode = (self.barcode or "").strip() or None
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Sale(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="sales")

    shop_name = models.CharField(max_length=150, editable=False, blank=True, default="")
    sold_at = models.DateTimeField(default=timezone.now)

    external_reference = models.CharField(
        max_length=100,
        null=True,
        blank=True,
    )
    checkout_id = models.UUIDField(null=True, blank=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "external_reference"],
                name="unique_shop_sale_reference",
            ),
            models.UniqueConstraint(
                fields=["shop", "checkout_id"],
                name="unique_shop_checkout",
            ),
        ]

    def save(self, *args, **kwargs):
        if self._state.adding and self.shop_id:
            self.shop_name = self.shop.name
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Sale #{self.id}"


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")

    product = models.ForeignKey(Product, on_delete=models.PROTECT)

    product_name = models.CharField(max_length=150, editable=False, blank=True, default="")
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="saleitem_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0),
                name="saleitem_price_non_negative",
            ),
        ]

    def clean(self):
        super().clean()

        if self.sale_id and self.product_id:
            if self.sale.shop_id != self.product.shop_id:
                raise ValidationError("Product and sale must belong to the same shop.")

    def save(self, *args, **kwargs):
        self.full_clean()
        if self._state.adding:
            self.product_name = self.product.name
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.product} x {self.quantity}"


# Maintain a record of every inventory change so that
# stock quantities can be explained and audited.
class Stocktake(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_id = models.UUIDField(editable=False)
    reason = models.CharField(max_length=255)
    counts = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["shop", "request_id"], name="unique_shop_stocktake"),
        ]


class SupplierInvoice(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    capture_id = models.UUIDField(editable=False)
    source_digest = models.CharField(max_length=64, editable=False)
    ocr_text = models.TextField()
    extracted = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    invoice_identity = models.CharField(max_length=64, null=True, editable=False)
    review_digest = models.CharField(max_length=64, blank=True, editable=False)
    reviewed = models.JSONField(null=True)
    confirmed_at = models.DateTimeField(null=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="confirmed_supplier_invoices",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["shop", "capture_id"], name="unique_shop_invoice_capture"),
            models.UniqueConstraint(fields=["shop", "source_digest"], name="unique_shop_invoice_source"),
            models.UniqueConstraint(fields=["shop", "invoice_identity"], name="unique_shop_supplier_invoice"),
        ]


class InventoryMovement(models.Model):

    class MovementType(models.TextChoices):
        OPENING = "opening", "Opening Stock"
        RESTOCK = "restock", "Restock"
        SALE = "sale", "Sale"
        ADJUSTMENT = "adjustment", "Stocktake adjustment"

    # Protect inventory history from accidental
    # deletion of the associated product.
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="inventory_movements",
    )

    # Identify which sale item caused a deduction.
    # Opening stock and restocking do not require a sale.
    sale_item = models.ForeignKey(
        SaleItem,
        on_delete=models.PROTECT,
        related_name="inventory_movements",
        null=True,
        blank=True,
    )

    movement_type = models.CharField(
        max_length=20,
        choices=MovementType.choices,
    )

    # Use a signed integer because restocking increases
    # inventory while sales decrease inventory.
    quantity_change = models.IntegerField()
    stocktake = models.ForeignKey(Stocktake, null=True, blank=True, on_delete=models.PROTECT)
    operation_id = models.UUIDField(null=True, blank=True, editable=False)
    supplier_invoice = models.ForeignKey(SupplierInvoice, null=True, blank=True, on_delete=models.PROTECT)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

        constraints = [
            # Enforce the correct direction and source
            # of each supported inventory movement.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        movement_type="opening",
                        stocktake__isnull=True,
                        quantity_change__gte=0,
                        sale_item__isnull=True,
                    )
                    | models.Q(
                        movement_type="restock",
                        stocktake__isnull=True,
                        quantity_change__gt=0,
                        sale_item__isnull=True,
                    )
                    | models.Q(
                        movement_type="sale",
                        stocktake__isnull=True,
                        quantity_change__lt=0,
                        sale_item__isnull=False,
                    )
                    | (
                        models.Q(movement_type="adjustment", stocktake__isnull=False, sale_item__isnull=True)
                        & ~models.Q(quantity_change=0)
                    )
                ),
                name="inventory_movement_valid_change",
            ),
            # Prevent the same sale item from generating
            # multiple inventory deductions.
            models.UniqueConstraint(
                fields=["sale_item"],
                name="unique_inventory_sale_item",
            ),
            models.UniqueConstraint(
                fields=["product", "operation_id"],
                name="unique_inventory_operation",
            ),
            models.UniqueConstraint(
                fields=["product", "supplier_invoice"], name="unique_product_invoice_movement",
            ),
            models.CheckConstraint(
                condition=models.Q(supplier_invoice__isnull=True) | models.Q(movement_type="restock"),
                name="supplier_invoice_restock_only",
            ),
        ]

    # Prevent inventory movements from referencing
    # a sale item belonging to a different product.
    def clean(self):
        super().clean()

        if self.sale_item_id and self.product_id:
            if self.sale_item.product_id != self.product_id:
                raise ValidationError("Sale item must belong to the selected product.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.product} | " f"{self.movement_type} | " f"{self.quantity_change}"


class ScannerPairing(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    session_digest = models.CharField(max_length=64, blank=True, default="", editable=False)
    claim_digest = models.CharField(max_length=64, blank=True)
    device_digest = models.CharField(max_length=64, blank=True)
    expires_at = models.DateTimeField()
    last_seen_at = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True)


class ScannerEvent(models.Model):
    pairing = models.ForeignKey(ScannerPairing, on_delete=models.CASCADE, related_name="events")
    event_id = models.UUIDField()
    barcode = models.CharField(max_length=64)

    class Meta:
        indexes = [models.Index(fields=["pairing", "id"], name="scanner_event_pair_cursor")]
        constraints = [
            models.UniqueConstraint(fields=["pairing", "event_id"], name="unique_scanner_event"),
        ]


class ReceiptShare(models.Model):
    sale = models.OneToOneField(Sale, on_delete=models.CASCADE, related_name="public_share")
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
