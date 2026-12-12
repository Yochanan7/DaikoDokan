from django.db import transaction
from django.db.models import Max, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers, status
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .inventory import MAX_STOCK_QUANTITY
from .models import InventoryMovement, Product, Shop, Stocktake
from .permissions import IsShopOwnerOrAdmin
from .receipts import ReceiptPagination
from .serializers import StrictQuantityField


class StocktakeConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Inventory changed after the count started. Refresh affected products and review the count again."


class CountInput(serializers.Serializer):
    product = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    expected = StrictQuantityField(min_value=0, max_value=MAX_STOCK_QUANTITY)
    physical = StrictQuantityField(min_value=0, max_value=MAX_STOCK_QUANTITY)
    revision = StrictQuantityField(min_value=0, max_value=2**63 - 1)


class StocktakeInput(serializers.Serializer):
    request_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=255)
    counts = CountInput(many=True, allow_empty=False, max_length=100)

    def validate_counts(self, counts):
        if len({count["product"] for count in counts}) != len(counts):
            raise serializers.ValidationError("Count each product once.")
        return sorted(counts, key=lambda count: count["product"])


class StocktakeSerializer(serializers.ModelSerializer):
    confirmed_by = serializers.CharField(source="user.username")

    class Meta:
        model = Stocktake
        fields = ["id", "reason", "counts", "confirmed_by", "created_at"]


class StocktakeSnapshotView(APIView):
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def get(self, request, pk):
        movement = InventoryMovement.objects.filter(product_id=OuterRef("pk")).order_by("-pk")
        product = get_object_or_404(
            Product.objects.filter(shop__owner=request.user).annotate(
                revision=Subquery(movement.values("pk")[:1]),
            ),
            pk=pk,
        )
        return Response({
            "id": product.pk, "name": product.name, "shop": product.shop_id,
            "stock_quantity": product.stock_quantity, "revision": product.revision or 0,
        })


class StocktakeView(generics.ListCreateAPIView):
    serializer_class = StocktakeSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]
    pagination_class = ReceiptPagination

    def get_queryset(self):
        return Stocktake.objects.filter(
            shop_id=self.kwargs["shop_id"], shop__owner=self.request.user,
        ).select_related("user").order_by("-id")

    def list(self, request, *args, **kwargs):
        get_object_or_404(Shop, pk=self.kwargs["shop_id"], owner=request.user)
        return super().list(request, *args, **kwargs)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        payload = StocktakeInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        shop = get_object_or_404(Shop.objects.select_for_update(), pk=self.kwargs["shop_id"], owner=request.user)
        counts = data["counts"]
        prior = self.get_queryset().filter(request_id=data["request_id"]).first()
        if prior is not None:
            original = [{field: item[field] for field in CountInput().fields} for item in prior.counts]
            if original != counts or prior.reason != data["reason"]:
                raise StocktakeConflict("This stocktake reference already confirmed a different count.")
            return Response(self.get_serializer(prior).data)

        ids = [count["product"] for count in counts]
        products = Product.objects.select_for_update().filter(shop=shop, pk__in=ids).order_by("pk")
        by_id = {product.pk: product for product in products}
        if len(by_id) != len(ids):
            raise serializers.ValidationError({"counts": "All products must belong to the selected shop."})
        revisions = dict(
            InventoryMovement.objects.filter(product_id__in=ids)
            .order_by().values("product_id").annotate(revision=Max("pk"))
            .values_list("product_id", "revision")
        )
        for count in counts:
            product = by_id[count["product"]]
            if product.stock_quantity is None:
                raise serializers.ValidationError({"counts": "Initialize inventory before counting untracked stock."})
            if product.stock_quantity != count["expected"] or revisions.get(product.pk, 0) != count["revision"]:
                raise StocktakeConflict()

        stocktake = Stocktake.objects.create(
            shop=shop, user=request.user, request_id=data["request_id"], reason=data["reason"],
            counts=[{
                **count, "name": by_id[count["product"]].name,
                "difference": count["physical"] - count["expected"],
            } for count in counts],
        )
        for count in stocktake.counts:
            if count["difference"]:
                product = by_id[count["product"]]
                product.stock_quantity = count["physical"]
                product.save(update_fields=["stock_quantity"])
                InventoryMovement.objects.create(
                    product=product, stocktake=stocktake,
                    movement_type=InventoryMovement.MovementType.ADJUSTMENT,
                    quantity_change=count["difference"],
                )
        return Response(self.get_serializer(stocktake).data, status=status.HTTP_201_CREATED)
