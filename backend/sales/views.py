from django.db.models import F
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from .models import Shop, Product, Sale, SaleItem
from .serializers import (
    ShopSerializer,
    ProductSerializer,
    SaleSerializer,
    SaleItemSerializer,
)

from rest_framework.views import APIView
from rest_framework.response import Response

from .analytics import (
    get_sales_summary,
    get_product_ranking,
    get_daily_revenue,
)

from rest_framework.views import APIView
from .permissions import IsShopOwnerOrAdmin

class ShopListView(generics.ListAPIView):
    serializer_class = ShopSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def get_queryset(self):
        if self.request.user.is_superuser:
            return Shop.objects.all()
        return Shop.objects.filter(owner=self.request.user)


class ProductListView(generics.ListAPIView):
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def get_queryset(self):
        if self.request.user.is_superuser:
            return Product.objects.all()
        return Product.objects.filter(shop__owner=self.request.user)


class SaleListView(generics.ListAPIView):
    serializer_class = SaleSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def get_queryset(self):
        if self.request.user.is_superuser:
            return Sale.objects.all()
        return Sale.objects.filter(shop__owner=self.request.user)


class SaleItemListView(generics.ListAPIView):
    serializer_class = SaleItemSerializer
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def get_queryset(self):
        items = SaleItem.objects.filter(
            product__shop_id=F('sale__shop_id')
        )

        if self.request.user.is_superuser:
            return items

        return items.filter(
            sale__shop__owner=self.request.user,
            product__shop__owner=self.request.user,
        )

class AnalyticsSummaryView(APIView):
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def get(self, request):
        owner = request.user

        return Response({
            "summary": get_sales_summary(owner),
            "product_ranking": get_product_ranking(owner),
            "daily_revenue": get_daily_revenue(owner),
        })