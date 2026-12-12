from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Shop, Product, SaleItem, InventoryMovement

# Keep inventory quantities within the supported
# integer range to prevent database overflow.
MAX_STOCK_QUANTITY = 2147483647


# Reject invalid quantities before they reach
# the database or affect inventory calculations.
def validate_quantity(quantity, allow_zero=False):

    minimum = 0 if allow_zero else 1

    if type(quantity) is not int or not minimum <= quantity <= MAX_STOCK_QUANTITY:
        raise ValidationError(
            f"Quantity must be an integer between "
            f"{minimum} and {MAX_STOCK_QUANTITY}."
        )


def get_locked_product(user, product_id):

    # Prevent unauthorized users from accessing inventory.
    if not user.is_authenticated:
        raise ValidationError("Authentication required.")

    if not (user.is_superuser or user.groups.filter(name="Shop Owner").exists()):
        raise ValidationError("Permission denied.")

    # Identify the parent shop without locking joined tables.
    shop_id = (
        Product.objects.filter(pk=product_id).values_list("shop_id", flat=True).first()
    )

    if shop_id is None:
        raise ValidationError("Product is unavailable.")

    # Lock the shop first to maintain consistent lock ordering.
    shops = Shop.objects.select_for_update()

    if not user.is_superuser:
        shops = shops.filter(owner=user)

    shop = shops.filter(pk=shop_id).first()

    if shop is None:
        raise ValidationError("Product is unavailable.")

    # Lock the product after securing its parent shop.
    product = (
        Product.objects.select_for_update()
        .filter(pk=product_id, shop_id=shop.pk)
        .first()
    )

    if product is None:
        raise ValidationError("Product is unavailable.")

    return product


# Activate inventory tracking exactly once using
# the shopkeeper's verified physical stock count.
@transaction.atomic
def initialize_stock(user, product_id, quantity):

    validate_quantity(quantity, allow_zero=True)

    product = get_locked_product(user, product_id)

    # Prevent repeated initialization from
    # overwriting an established stock balance.
    if (
        product.stock_quantity is not None
        or product.stock_tracking_started_at is not None
    ):
        raise ValidationError("Inventory tracking is already active.")

    # Establish the starting balance and timestamp.
    product.stock_quantity = quantity
    product.stock_tracking_started_at = timezone.now()

    product.save(
        update_fields=[
            "stock_quantity",
            "stock_tracking_started_at",
        ]
    )

    # Record the opening balance for future auditing.
    InventoryMovement.objects.create(
        product=product,
        movement_type=InventoryMovement.MovementType.OPENING,
        quantity_change=quantity,
    )

    return product


# Increase existing inventory while preserving
# an auditable record of incoming stock.
@transaction.atomic
def restock_product(user, product_id, quantity, *, operation_id=None):

    validate_quantity(quantity)

    product = get_locked_product(user, product_id)

    if operation_id is not None:
        prior = InventoryMovement.objects.filter(product=product, operation_id=operation_id).first()
        if prior is not None:
            if prior.quantity_change != quantity or prior.movement_type != InventoryMovement.MovementType.RESTOCK:
                raise ValidationError("This restock reference already recorded a different quantity.")
            return product

    return restock_locked_product(product, quantity, operation_id=operation_id)


def restock_locked_product(product, quantity, *, operation_id=None, supplier_invoice=None):
    """Record received stock after the caller locks the shop and product."""
    validate_quantity(quantity)
    # Require a verified opening balance before
    # accepting additional inventory.
    if product.stock_quantity is None or product.stock_tracking_started_at is None:
        raise ValidationError("Initialize inventory before restocking.")

    # Prevent integer overflow when adding stock.
    new_quantity = product.stock_quantity + quantity

    if new_quantity > MAX_STOCK_QUANTITY:
        raise ValidationError("Maximum stock quantity exceeded.")

    # Update the current inventory balance.
    product.stock_quantity = new_quantity

    product.save(update_fields=["stock_quantity"])

    # Record why the inventory balance increased.
    InventoryMovement.objects.create(
        product=product,
        movement_type=InventoryMovement.MovementType.RESTOCK,
        quantity_change=quantity,
        operation_id=operation_id,
        supplier_invoice=supplier_invoice,
    )

    return product



@transaction.atomic
def deduct_stock(
    user,
    sale_item_id,
    *,
    csv_import=False,
    same_day_policy=None,
):

    # Retrieve the actual recorded sale item.
    sale_item = SaleItem.objects.filter(pk=sale_item_id).first()

    if sale_item is None:
        raise ValidationError("Sale item is unavailable.")

    # Verify ownership and lock the product.
    product = get_locked_product(
        user,
        sale_item.product_id,
    )

    # Prevent cross-shop inventory deductions.
    if sale_item.sale.shop_id != product.shop_id:
        raise ValidationError("Invalid sale item ownership.")

    # Allow sales for products with unknown stock.
    if product.stock_quantity is None:
        return product

    # Prevent the same sale item from deducting stock twice.
    if InventoryMovement.objects.filter(sale_item=sale_item).exists():
        raise ValidationError("Stock has already been deducted.")

    # Protect opening stock from historical CSV sales.
    if csv_import:

        local_timezone = timezone.get_default_timezone()

        sale_date = timezone.localdate(
            sale_item.sale.sold_at,
            timezone=local_timezone,
        )

        activation_date = timezone.localdate(
            product.stock_tracking_started_at,
            timezone=local_timezone,
        )

        # Older transactions are already reflected
        # in the physical opening stock.
        if sale_date < activation_date:
            return product

        # Same-day CSV sales require an explicit decision
        # because CSV records contain dates without times.
        if sale_date == activation_date:

            if same_day_policy == "historical":
                return product

            if same_day_policy != "deduct":
                raise ValidationError(
                    "Same-day CSV sales require an explicit " "inventory policy."
                )

    else:

        # Manual sales contain precise timestamps.
        if sale_item.sale.sold_at < product.stock_tracking_started_at:
            return product

    # Prevent invalid quantities and overselling.
    validate_quantity(sale_item.quantity)

    if sale_item.quantity > product.stock_quantity:
        raise ValidationError("Insufficient stock.")

    # Update only the inventory balance.
    product.stock_quantity -= sale_item.quantity

    product.save(update_fields=["stock_quantity"])

    # Maintain an auditable record of stock deductions.
    InventoryMovement.objects.create(
        product=product,
        sale_item=sale_item,
        movement_type=InventoryMovement.MovementType.SALE,
        quantity_change=-sale_item.quantity,
    )

    return product
