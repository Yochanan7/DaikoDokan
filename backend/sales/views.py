from django.db.models import F
from rest_framework import generics, filters
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework.response import Response

from .models import Shop, Product, Sale, SaleItem

from .serializers import (
    ShopSerializer,
    ProductSerializer,
    SaleSerializer,
    SaleItemSerializer,
    SaleFilterSerializer,
    SaleCreateSerializer,
    AnalyticsFilterSerializer,
)

from .analytics import (
    get_sales_summary,
    get_product_ranking,
    get_daily_revenue,
    get_product_performance,
    get_period_sales,
    get_period_comparison,
)

from .permissions import IsShopOwnerOrAdmin

from.storytelling import get_business_stories


# SHOP API
class ShopListView(generics.ListCreateAPIView):
    serializer_class = ShopSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    filter_backends = [
        filters.SearchFilter,
        filters.OrderingFilter,
    ]

    search_fields = ["name", "address"]
    ordering_fields = ["name", "created_at", "id"]
    ordering = ["id"]

    def get_queryset(self):
        if self.request.user.is_superuser:
            return Shop.objects.all()

        return Shop.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class ShopDetailView(ShopListView, generics.RetrieveUpdateAPIView):
    http_method_names = ["get", "patch", "head", "options"]
    filter_backends = []

    def get(self, request, *args, **kwargs):
        return self.retrieve(request, *args, **kwargs)


# PRODUCT API
class ProductListView(generics.ListCreateAPIView):
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    filter_backends = [
        filters.SearchFilter,
        filters.OrderingFilter,
    ]

    search_fields = ["name"]
    ordering_fields = ["name", "price", "id"]
    ordering = ["id"]

    def get_queryset(self):
        if self.request.user.is_superuser:
            return Product.objects.all()

        return Product.objects.filter(shop__owner=self.request.user)


class ProductDetailView(ProductListView, generics.RetrieveUpdateAPIView):
    http_method_names = ["get", "patch", "head", "options"]
    filter_backends = []

    def get(self, request, *args, **kwargs):
        return self.retrieve(request, *args, **kwargs)


# SALES API
class SaleListView(generics.ListCreateAPIView):

    def get_serializer_class(self):
        if self.request.method == "POST":
            return SaleCreateSerializer

        return SaleSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sale = serializer.save()

        return Response(
            SaleSerializer(sale).data,
            status=201,
        )

    serializer_class = SaleSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["sold_at", "id"]
    ordering = ["-sold_at", "-id"]

    def get_queryset(self):
        queryset = Sale.objects.all()

        if not self.request.user.is_superuser:
            queryset = queryset.filter(shop__owner=self.request.user)

        return queryset

    def filter_queryset(self, queryset):
        validator = SaleFilterSerializer(data=self.request.query_params)

        validator.is_valid(raise_exception=True)
        data = validator.validated_data

        if "shop" in data:
            queryset = queryset.filter(shop_id=data["shop"])

        if "start_date" in data:
            queryset = queryset.filter(sold_at__date__gte=data["start_date"])

        if "end_date" in data:
            queryset = queryset.filter(sold_at__date__lte=data["end_date"])

        return super().filter_queryset(queryset)


class SaleDetailView(SaleListView, generics.RetrieveAPIView):
    http_method_names = ["get", "head", "options"]
    filter_backends = []

    def filter_queryset(self, queryset):
        return queryset

    def get(self, request, *args, **kwargs):
        return self.retrieve(request, *args, **kwargs)


# SALE ITEM API
class SaleItemListView(generics.ListAPIView):
    serializer_class = SaleItemSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def get_queryset(self):
        items = SaleItem.objects.filter(product__shop_id=F("sale__shop_id"))

        if self.request.user.is_superuser:
            return items

        return items.filter(
            sale__shop__owner=self.request.user,
            product__shop__owner=self.request.user,
        )


class SaleItemDetailView(SaleItemListView, generics.RetrieveAPIView):

    def get(self, request, *args, **kwargs):
        return self.retrieve(request, *args, **kwargs)


# Provide business analytics through a protected API
# without exposing another shop owner's financial data.
class AnalyticsSummaryView(APIView):
    permission_classes = [
        IsAuthenticated,
        IsShopOwnerOrAdmin,
    ]

    def get(self, request):
        owner = request.user

        # Validate incoming filters to prevent invalid
        # dates and product identifiers from reaching the engine.
        validator = AnalyticsFilterSerializer(data=request.query_params)
        validator.is_valid(raise_exception=True)
        filters = validator.validated_data

        # Build the analytics response while preserving
        # compatibility with existing API consumers.
        result = {
            "summary": get_sales_summary(owner, **filters),
            "product_ranking": get_product_ranking(owner, **filters),
            "daily_revenue": get_daily_revenue(owner, **filters),
            "product_performance": get_product_performance(owner, **filters),
            "daily_sales": get_period_sales(owner, "daily", **filters),
            "weekly_sales": get_period_sales(owner, "weekly", **filters),
            "monthly_sales": get_period_sales(owner, "monthly", **filters),
        }

        # Only compare periods when both dates are supplied,
        # because a fair comparison requires a defined duration.
        result["comparison"] = None

        if "start_date" in filters and "end_date" in filters:
            result["comparison"] = get_period_comparison(owner, **filters)

        return Response(result)


from rest_framework.parsers import MultiPartParser
from .serializers import SaleCSVImportSerializer
from .importers import import_sales_csv, CSVImportError


class SaleCSVImportView(APIView):

    permission_classes = [
        IsAuthenticated,
        IsShopOwnerOrAdmin,
    ]

    parser_classes = [MultiPartParser]

    def post(self, request):

        serializer = SaleCSVImportSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        try:
            result = import_sales_csv(
                user=request.user,
                shop_id=serializer.validated_data["shop"],
                uploaded_file=serializer.validated_data["file"],
            )

        except CSVImportError as exc:
            return Response(
                {"error": str(exc)},
                status=400,
            )

        return Response(result, status=201)

# Expose business stories through a protected endpoint
# while preserving authentication and role-based access.
class BusinessStoryView(APIView):

    permission_classes = [
        IsAuthenticated,
        IsShopOwnerOrAdmin,
    ]

    def get(self, request):

        # Reuse existing validation to reject invalid
        # dates and product filters.
        validator = AnalyticsFilterSerializer(
            data=request.query_params
        )

        validator.is_valid(raise_exception=True)

        # Use the authenticated user rather than accepting
        # an owner identifier from the client.
        stories = get_business_stories(
            request.user,
            **validator.validated_data,
        )

        return Response(stories)