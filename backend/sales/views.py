from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from .models import Shop, Product, Sale, SaleItem
from .serializers import (
    ShopSerializer,
    ProductSerializer,
    SaleSerializer,
    SaleItemSerializer,
)


class ShopListView(generics.ListAPIView):
    serializer_class = ShopSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Shop.objects.filter(owner=self.request.user)


class ProductListView(generics.ListAPIView):
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Product.objects.filter(shop__owner=self.request.user)


class SaleListView(generics.ListAPIView):
    serializer_class = SaleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Sale.objects.filter(shop__owner=self.request.user)


class SaleItemListView(generics.ListAPIView):
    serializer_class = SaleItemSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return SaleItem.objects.filter(
            sale__shop__owner=self.request.user, product__shop__owner=self.request.user
        )
