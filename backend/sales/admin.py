from django.contrib import admin

from .models import (
    Shop,
    Product,
    Sale,
    SaleItem,
    InventoryMovement,
)


# Protect shop ownership and prevent cascading
# deletion of business records.
@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):

    list_display = ("id", "name", "owner")
    search_fields = ("name",)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return ("owner",)
        return ()

    def has_delete_permission(self, request, obj=None):
        return False


# Prevent administrators from bypassing
# the inventory management service.
@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "name",
        "shop",
        "price",
        "stock_quantity",
    )

    search_fields = ("name",)
    list_filter = ("shop",)

    readonly_fields = (
        "stock_quantity",
        "stock_tracking_started_at",
    )

    def get_readonly_fields(self, request, obj=None):

        if obj:
            return self.readonly_fields + ("shop",)

        return self.readonly_fields

    # Save only permitted fields so an outdated
    # admin form cannot overwrite current inventory.
    def save_model(self, request, obj, form, change):

        if change:
            obj.save(update_fields=["name", "price", "barcode", "menu_category"])
        else:
            super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        return False


# Preserve transaction and audit records by
# allowing inspection but blocking direct changes.
class ReadOnlyAdmin(admin.ModelAdmin):

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# Keep recorded sales available for inspection
# without allowing unsafe transaction corrections.
@admin.register(Sale)
class SaleAdmin(ReadOnlyAdmin):

    list_display = (
        "id",
        "shop",
        "sold_at",
        "external_reference",
    )

    list_filter = ("shop",)


# Protect individual sale items from changes
# that could invalidate inventory deductions.
@admin.register(SaleItem)
class SaleItemAdmin(ReadOnlyAdmin):

    list_display = (
        "id",
        "sale",
        "product",
        "quantity",
        "unit_price",
    )


# Expose inventory history for auditing while
# preserving the integrity of stock movements.
@admin.register(InventoryMovement)
class InventoryMovementAdmin(ReadOnlyAdmin):

    list_display = (
        "id",
        "product",
        "movement_type",
        "quantity_change",
        "created_at",
    )

    list_filter = ("movement_type",)
