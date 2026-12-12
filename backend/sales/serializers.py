from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.exceptions import APIException
from .models import (
    Shop,
    Product,
    Sale,
    SaleItem,
    InventoryMovement,
)

from .inventory import deduct_stock, initialize_stock, MAX_STOCK_QUANTITY


class ShopSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shop
        fields = ["id", "name", "address", "created_at"]


# Prevent automatic conversion of strings, decimals
# and boolean values into inventory quantities.
class StrictQuantityField(serializers.IntegerField):

    def to_internal_value(self, data):

        if type(data) is not int:
            raise serializers.ValidationError("Quantity must be an integer.")

        return super().to_internal_value(data)


class ProductSerializer(serializers.ModelSerializer):
    duplicate_barcode_message = "This barcode is already registered in this shop."

    price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
    )

    opening_quantity = StrictQuantityField(min_value=0, max_value=MAX_STOCK_QUANTITY, required=False, write_only=True)

    barcode = serializers.CharField(
        max_length=64, required=False, allow_blank=True, allow_null=True,
    )

    class Meta:
        model = Product
        fields = ["id", "shop", "name", "price", "barcode", "menu_category", "opening_quantity"]
        # Optional barcode needs explicit validation rather than an implicit
        # required-field rule from a generated unique-together validator.
        validators = []

    def validate_barcode(self, value):
        return (value or "").strip() or None

    def _barcode_exists(self, shop, barcode):
        if not barcode or shop is None:
            return False
        matches = Product.objects.filter(shop=shop, barcode=barcode)
        if self.instance is not None:
            matches = matches.exclude(pk=self.instance.pk)
        return matches.exists()

    def validate(self, attrs):
        if self.instance is not None and "opening_quantity" in attrs:
            raise serializers.ValidationError({"opening_quantity": "Use the existing inventory workflow to initialize stock."})
        shop = attrs.get("shop", self.instance.shop_id if self.instance else None)
        if self._barcode_exists(shop, attrs.get("barcode")):
            raise serializers.ValidationError({"barcode": self.duplicate_barcode_message})
        return attrs

    def create(self, validated_data):
        opening = validated_data.pop("opening_quantity", None)
        try:
            with transaction.atomic():
                if opening is not None:
                    # Acquire the parent lock before inserting a row with a shop foreign key.
                    Shop.objects.select_for_update().get(pk=validated_data["shop"].pk)
                product = super().create(validated_data)
                if opening is not None:
                    initialize_stock(self.context["request"].user, product.pk, opening)
                return product
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"opening_quantity": exc.messages})
        except IntegrityError:
            if self._barcode_exists(validated_data.get("shop"), validated_data.get("barcode")):
                raise serializers.ValidationError({"barcode": self.duplicate_barcode_message})
            raise

    # Restrict shop selection to authorized owners
    # so products cannot be assigned to another business.
    def get_fields(self):

        fields = super().get_fields()
        request = self.context.get("request")

        if request and request.user.is_authenticated:
            if not request.user.is_superuser:
                fields["shop"].queryset = Shop.objects.filter(owner=request.user)
        else:
            fields["shop"].queryset = Shop.objects.none()

        return fields

    # Prevent existing products from being transferred
    # to another shop, which would corrupt ownership.
    def validate_shop(self, value):

        if self.instance is not None:
            if value.pk != self.instance.shop_id:
                raise serializers.ValidationError(
                    "A product cannot be transferred to another shop."
                )

        return value

    # Update only permitted product details so stale
    # objects cannot overwrite newer inventory balances.
    def update(self, instance, validated_data):

        updated_fields = []

        for field in ("name", "price", "barcode", "menu_category"):

            if field in validated_data:
                setattr(instance, field, validated_data[field])
                updated_fields.append(field)

        if updated_fields:
            try:
                with transaction.atomic():
                    instance.save(update_fields=updated_fields)
            except IntegrityError:
                if self._barcode_exists(instance.shop_id, validated_data.get("barcode")):
                    raise serializers.ValidationError({"barcode": self.duplicate_barcode_message})
                raise

        # Retrieve the latest database values instead
        # of returning outdated inventory information.
        instance.refresh_from_db()

        return instance


class BarcodeLookupSerializer(serializers.Serializer):
    shop = serializers.IntegerField(min_value=1, max_value=9223372036854775807)
    barcode = serializers.CharField(max_length=64)


class ShopFilterSerializer(serializers.Serializer):
    shop = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)


class SaleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sale
        fields = ["id", "shop", "sold_at"]


class SaleItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SaleItem
        fields = ["id", "sale", "product", "quantity", "unit_price"]


class AnalyticsFilterSerializer(serializers.Serializer):
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)
    product_id = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    shop = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)

    def validate(self, data):
        start_date = data.get("start_date")
        end_date = data.get("end_date")

        if start_date and end_date:

            # Prevent reversed reporting periods.
            if start_date > end_date:
                raise serializers.ValidationError(
                    "Start date cannot be after end date."
                )

            # Ensure enough calendar days exist to calculate
            # an equal-length previous reporting period.
            duration = (end_date - start_date).days + 1
            available_days = start_date.toordinal() - 1

            if duration > available_days:
                raise serializers.ValidationError(
                    "The selected date range cannot produce "
                    "a valid previous period."
                )

        return data

class SaleFilterSerializer(ShopFilterSerializer):
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)

    def validate(self, data):
        start = data.get("start_date")
        end = data.get("end_date")

        if start and end and start > end:
            raise serializers.ValidationError("Start date cannot be after end date.")

        return data

class SaleItemInputSerializer(serializers.Serializer):
    product = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    expected_unit_price = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=0, required=False,
    )

    # Keep sale quantities consistent with inventory validation.
    quantity = StrictQuantityField(
        min_value=1,
        max_value=2147483647,
    )

class PriceChanged(APIException):
    status_code = 409
    default_detail = "Catalog prices changed. Review the new total before confirming."


class CheckoutConflict(APIException):
    status_code = 409
    default_detail = "This checkout was already recorded with different items."


class SaleCreateSerializer(serializers.Serializer):
    shop = serializers.PrimaryKeyRelatedField(queryset=Shop.objects.none())
    checkout_id = serializers.UUIDField(required=False)
    items = SaleItemInputSerializer(
        many=True,
        allow_empty=False,
        max_length=100,
    )

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")

        if request and request.user.is_authenticated:
            if request.user.is_superuser:
                fields["shop"].queryset = Shop.objects.all()
            else:
                fields["shop"].queryset = Shop.objects.filter(owner=request.user)

        return fields

    def validate(self, data):
        shop = data["shop"]
        product_ids = set()

        for item in data["items"]:
            product_id = item["product"]

            if product_id in product_ids:
                raise serializers.ValidationError(
                    {"items": "Duplicate products are not allowed."}
                )

            product_ids.add(product_id)

        valid_ids = set(
            Product.objects.filter(
                shop=shop,
                id__in=product_ids,
            ).values_list("id", flat=True)
        )

        if valid_ids != product_ids:
            raise serializers.ValidationError(
                {"items": "All products must belong to the selected shop."}
            )

        return data

    def create(self, validated_data):
        from django.db import transaction
        from django.core.exceptions import ValidationError

        user = self.context["request"].user

        try:
            with transaction.atomic():
                shops = Shop.objects.select_for_update()

                if not user.is_superuser:
                    shops = shops.filter(owner=user)

                shop = shops.filter(pk=validated_data["shop"].pk).first()

                if shop is None:
                    raise serializers.ValidationError({"shop": "Shop is unavailable."})

                items = validated_data["items"]
                checkout_id = validated_data.get("checkout_id")
                if checkout_id is not None:
                    # The shop lock serializes confirmations, including retries.
                    recorded = Sale.objects.filter(shop=shop, checkout_id=checkout_id).first()
                    if recorded is not None:
                        original = dict(recorded.items.values_list("product_id", "quantity"))
                        attempted = {item["product"]: item["quantity"] for item in items}
                        if original != attempted:
                            raise CheckoutConflict()
                        return recorded

                products = {
                    product.pk: product
                    for product in Product.objects.select_for_update()
                    .filter(
                        shop=shop,
                        pk__in=[item["product"] for item in items],
                    )
                    .order_by("pk")
                }

                if len(products) != len(items):
                    raise serializers.ValidationError(
                        {"items": "One or more products are unavailable."}
                    )

                # Compare under the same product locks used to record the sale.
                # A replay above must return the original, even if prices moved.
                if any(
                    "expected_unit_price" in item
                    and item["expected_unit_price"] != products[item["product"]].price
                    for item in items
                ):
                    raise PriceChanged({"detail": PriceChanged.default_detail, "code": "price_changed"})

                sale = Sale.objects.create(shop=shop, checkout_id=checkout_id)

                for item in items:
                    product = products[item["product"]]
                    # Record the sale item before deducting inventory
                    # so every stock movement has a transaction reference.
                    sale_item = SaleItem.objects.create(
                        sale=sale,
                        product=product,
                        quantity=item["quantity"],
                        unit_price=product.price,
                    )

                    # Deduct inventory within the existing atomic transaction
                    # so insufficient stock cancels the entire sale.
                    deduct_stock(user, sale_item.pk)
                return sale

        except ValidationError as exc:
            raise serializers.ValidationError(exc.messages)


class SaleCSVImportSerializer(serializers.Serializer):

    shop = serializers.IntegerField(
        min_value=1,
        max_value=9223372036854775807,
    )

    file = serializers.FileField()

    # Allow shopkeepers to decide whether same-day
    # transactions should affect their opening stock.
    same_day_policy = serializers.ChoiceField(
        choices=["historical", "deduct"],
        required=False,
    )

    # Prevent unsupported or oversized files
    # from reaching the CSV processing engine.
    def validate_file(self, value):

        if not value.name.lower().endswith(".csv"):
            raise serializers.ValidationError("Only CSV files are allowed.")

        if value.size > 1024 * 1024:
            raise serializers.ValidationError("File exceeds 1 MB.")

        return value


# Expose current inventory without allowing clients
# to overwrite stock through ordinary product updates.
class InventorySerializer(serializers.ModelSerializer):

    class Meta:
        model = Product

        fields = [
            "id",
            "shop",
            "name",
            "price",
            "stock_quantity",
            "stock_tracking_started_at",
        ]

        read_only_fields = fields



# Allow zero because a shopkeeper may begin
# inventory tracking with an empty shelf.
class StockInitializeSerializer(serializers.Serializer):

    quantity = StrictQuantityField(
        min_value=0,
        max_value=MAX_STOCK_QUANTITY,
    )


# Require positive quantities because restocking
# must increase the existing inventory balance.
class StockRestockSerializer(serializers.Serializer):
    operation_id = serializers.UUIDField(required=False)

    quantity = StrictQuantityField(
        min_value=1,
        max_value=MAX_STOCK_QUANTITY,
    )


# Expose inventory history for auditing without
# allowing clients to modify recorded movements.
class InventoryMovementSerializer(serializers.ModelSerializer):
    reason = serializers.CharField(source="stocktake.reason", default=None, read_only=True)

    class Meta:
        model = InventoryMovement

        fields = [
            "id",
            "product",
            "sale_item",
            "movement_type",
            "quantity_change",
            "reason",
            "supplier_invoice",
            "created_at",
        ]

        read_only_fields = fields
