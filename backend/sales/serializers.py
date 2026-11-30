from rest_framework import serializers
from .models import Shop, Product, Sale, SaleItem

class ShopSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shop
        fields = ["id", "name", "address", "created_at"]


class ProductSerializer(serializers.ModelSerializer):
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)

    class Meta:
        model = Product
        fields = ["id", "shop", "name", "price"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")

        if request and request.user.is_authenticated:
            if not request.user.is_superuser:
                fields["shop"].queryset = Shop.objects.filter(owner=request.user)
        else:
            fields["shop"].queryset = Shop.objects.none()

        return fields

    def validate_shop(self, value):
        if self.instance is not None:
            if value.pk != self.instance.shop_id:
                raise serializers.ValidationError(
                    "A product cannot be transferred to another shop."
                )

        return value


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
    product_id = serializers.IntegerField(required=False, min_value=1)

    def validate(self, data):
        start_date = data.get("start_date")
        end_date = data.get("end_date")

        if start_date and end_date:
            if start_date > end_date:
                raise serializers.ValidationError(
                    "Start date cannot be after end date."
                )

        return data


class SaleFilterSerializer(serializers.Serializer):
    shop = serializers.IntegerField(required=False, min_value=1)
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)

    def validate(self, data):
        start = data.get("start_date")
        end = data.get("end_date")

        if start and end and start > end:
            raise serializers.ValidationError("Start date cannot be after end date.")

        return data


class SaleItemInputSerializer(serializers.Serializer):
    product = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(
        min_value=1,
        max_value=2147483647,
    )


class SaleCreateSerializer(serializers.Serializer):
    shop = serializers.PrimaryKeyRelatedField(
        queryset=Shop.objects.none()
    )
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
                fields["shop"].queryset = Shop.objects.filter(
                    owner=request.user
                )

        return fields

    def validate(self, data):
        shop = data["shop"]
        product_ids = set()

        for item in data["items"]:
            product_id = item["product"]

            if product_id in product_ids:
                raise serializers.ValidationError({
                    "items": "Duplicate products are not allowed."
                })

            product_ids.add(product_id)

        valid_ids = set(
            Product.objects.filter(
                shop=shop,
                id__in=product_ids,
            ).values_list("id", flat=True)
        )

        if valid_ids != product_ids:
            raise serializers.ValidationError({
                "items": "All products must belong to the selected shop."
            })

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

                shop = shops.filter(
                    pk=validated_data["shop"].pk
                ).first()

                if shop is None:
                    raise serializers.ValidationError({
                        "shop": "Shop is unavailable."
                    })

                items = validated_data["items"]

                products = {
                    product.pk: product
                    for product in Product.objects.select_for_update()
                    .filter(
                        shop=shop,
                        pk__in=[item["product"] for item in items],
                    ).order_by("pk")
                }

                if len(products) != len(items):
                    raise serializers.ValidationError({
                        "items": "One or more products are unavailable."
                    })

                sale = Sale.objects.create(shop=shop)

                for item in items:
                    product = products[item["product"]]

                    SaleItem.objects.create(
                        sale=sale,
                        product=product,
                        quantity=item["quantity"],
                        unit_price=product.price,
                    )

                return sale

        except ValidationError as exc:
            raise serializers.ValidationError(exc.messages)


class SaleCSVImportSerializer(serializers.Serializer):
    shop = serializers.IntegerField(
        min_value=1,
        max_value=9223372036854775807,
    )
    file = serializers.FileField()

    def validate_file(self, value):
        if not value.name.lower().endswith(".csv"):
            raise serializers.ValidationError(
                "Only CSV files are allowed."
            )

        if value.size > 1024 * 1024:
            raise serializers.ValidationError(
                "File exceeds 1 MB."
            )

        return value
