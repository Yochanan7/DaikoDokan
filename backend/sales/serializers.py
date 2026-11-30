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
