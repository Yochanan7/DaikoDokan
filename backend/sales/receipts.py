from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import DecimalField, ExpressionWrapper, F, Prefetch, Q, Sum
from django.db.models.functions import TruncTime
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated

from .models import Sale, SaleItem, Shop
from .permissions import IsShopOwnerOrAdmin

KATHMANDU = ZoneInfo("Asia/Kathmandu")
SALE_TOTAL = ExpressionWrapper(
    F("items__unit_price") * F("items__quantity"),
    output_field=DecimalField(max_digits=30, decimal_places=2),
)


class ReceiptFilters(serializers.Serializer):
    shop = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    period = serializers.ChoiceField(
        choices=["all", "today", "yesterday", "week", "month", "custom"],
        default="all",
    )
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)
    start_time = serializers.TimeField(required=False, input_formats=["%H:%M"])
    end_time = serializers.TimeField(required=False, input_formats=["%H:%M"])
    number = serializers.RegexField(r"\A#?[0-9]{1,19}\Z", required=False, max_length=20)

    def validate(self, data):
        start, end = data.get("start_date"), data.get("end_date")
        if data["period"] == "custom":
            if start is None or end is None:
                raise serializers.ValidationError("Enter both dates for a custom range.")
            if start > end:
                raise serializers.ValidationError("Start date must be on or before the end date.")

        first, last = data.get("start_time"), data.get("end_time")
        if (first is None) != (last is None):
            raise serializers.ValidationError("Enter both times for an hour range.")
        if first is not None and first == last:
            raise serializers.ValidationError("Start and end times must be different.")

        number = data.get("number")
        if number:
            data["number"] = int(number.lstrip("#"))
            if not 1 <= data["number"] <= 2**63 - 1:
                raise serializers.ValidationError({"number": "Enter a valid receipt number."})
        return data


def receipt_dates(filters, today):
    period = filters["period"]
    if period == "today":
        return today, today
    if period == "yesterday":
        yesterday = today - timedelta(days=1)
        return yesterday, yesterday
    if period == "week":
        monday = today - timedelta(days=today.weekday())
        return monday, monday + timedelta(days=6)
    if period == "month":
        first = today.replace(day=1)
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        return first, last
    if period == "custom":
        return filters["start_date"], filters["end_date"]
    return None, None


class ReceiptSummarySerializer(serializers.Serializer):
    id = serializers.CharField()
    sold_at = serializers.DateTimeField(default_timezone=KATHMANDU)
    total = serializers.DecimalField(max_digits=30, decimal_places=2)


class ReceiptItemSerializer(serializers.Serializer):
    name = serializers.CharField(source="product.name")
    quantity = serializers.IntegerField()
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    total = serializers.SerializerMethodField()

    def get_total(self, item):
        return format(item.unit_price * item.quantity, ".2f")


class ReceiptSerializer(ReceiptSummarySerializer):
    shop_name = serializers.CharField(source="shop.name")
    items = ReceiptItemSerializer(source="receipt_items", many=True)
    total = serializers.SerializerMethodField()

    def get_total(self, sale):
        total = sum((item.unit_price * item.quantity for item in sale.receipt_items), Decimal("0.00"))
        return format(total, ".2f")


class ReceiptPagination(PageNumberPagination):
    page_size = 20


@method_decorator(never_cache, name="dispatch")
class ReceiptListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]
    serializer_class = ReceiptSummarySerializer
    pagination_class = ReceiptPagination

    def get_queryset(self):
        validator = ReceiptFilters(data=self.request.query_params)
        validator.is_valid(raise_exception=True)
        filters = validator.validated_data
        shop = get_object_or_404(Shop.objects.filter(owner=self.request.user), pk=filters["shop"])
        sales = Sale.objects.filter(shop=shop)

        start, end = receipt_dates(filters, timezone.localdate(timezone=KATHMANDU))
        # MySQL cannot store dates before year 1000. Open boundaries avoid
        # converting extreme dates outside the database or Python range.
        if start is not None and start >= date(1000, 1, 2):
            sales = sales.filter(sold_at__gte=datetime.combine(start, time.min, KATHMANDU))
        if end is not None and end < date(1000, 1, 1):
            sales = sales.none()
        if end is not None and end < date.max:
            upper = datetime.combine(end + timedelta(days=1), time.min, KATHMANDU)
            sales = sales.filter(sold_at__lt=upper)

        if "start_time" in filters:
            start_time, end_time = filters["start_time"], filters["end_time"]
            sales = sales.alias(local_time=TruncTime("sold_at", tzinfo=KATHMANDU))
            lower, upper = Q(local_time__gte=start_time), Q(local_time__lt=end_time)
            sales = sales.filter(lower & upper if start_time < end_time else lower | upper)

        if "number" in filters:
            sales = sales.filter(pk=filters["number"])
        return sales.annotate(total=Sum(
            SALE_TOTAL, filter=Q(items__product__shop_id=F("shop_id")), default=Decimal("0.00"),
        )).order_by("-sold_at", "-pk")


@method_decorator(never_cache, name="dispatch")
class ReceiptDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]
    serializer_class = ReceiptSerializer

    def get_queryset(self):
        return self.with_receipt_items(Sale.objects.filter(shop__owner=self.request.user))

    @staticmethod
    def with_receipt_items(sales):
        items = SaleItem.objects.select_related("product").filter(product__shop_id=F("sale__shop_id")).order_by("pk")
        return sales.select_related("shop").prefetch_related(Prefetch("items", queryset=items, to_attr="receipt_items"))
