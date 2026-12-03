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
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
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

    def __str__(self):
        return self.name


class Meta:
    constraints = [
        # Preserve the existing monetary validation.
        models.CheckConstraint(
            condition=models.Q(price__gte=0),
            name="product_price_non_negative",
        ),
        # Prevent inventory from falling below zero
        # while allowing unknown stock quantities.
        models.CheckConstraint(
            condition=(
                models.Q(stock_quantity__isnull=True) | models.Q(stock_quantity__gte=0)
            ),
            name="product_stock_non_negative",
        ),
        # Require stock quantity and tracking activation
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

    def __str__(self):
        return self.name


class Sale(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="sales")

    sold_at = models.DateTimeField(default=timezone.now)

    external_reference = models.CharField(
        max_length=100,
        null=True,
        blank=True,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "external_reference"],
                name="unique_shop_sale_reference",
            ),
        ]

    def __str__(self):
        return f"Sale #{self.id}"


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")

    product = models.ForeignKey(Product, on_delete=models.PROTECT)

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
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.product} x {self.quantity}"


# Maintain a record of every inventory change so that
# stock quantities can be explained and audited.
class InventoryMovement(models.Model):

    class MovementType(models.TextChoices):
        OPENING = "opening", "Opening Stock"
        RESTOCK = "restock", "Restock"
        SALE = "sale", "Sale"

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
                        quantity_change__gte=0,
                        sale_item__isnull=True,
                    )
                    | models.Q(
                        movement_type="restock",
                        quantity_change__gt=0,
                        sale_item__isnull=True,
                    )
                    | models.Q(
                        movement_type="sale",
                        quantity_change__lt=0,
                        sale_item__isnull=False,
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
