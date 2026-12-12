from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ReceiptShare, Sale
from .permissions import IsShopOwnerOrAdmin
from .receipts import ReceiptDetailView, ReceiptSerializer
from .secure_transport import require_secure_transport

SHARE_LIFETIME = timedelta(hours=24)


class ReceiptShareToken(serializers.Serializer):
    token = serializers.RegexField(r"\A[A-Za-z0-9_-]{43}\Z", max_length=43, trim_whitespace=False)


def digest(token):
    return sha256(token.encode("ascii")).hexdigest()


@method_decorator(never_cache, name="dispatch")
class ReceiptShareView(APIView):
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def initial(self, request, *args, **kwargs):
        require_secure_transport(request, "Receipt sharing requires HTTPS.")
        super().initial(request, *args, **kwargs)

    def owned_sale(self, request, pk):
        return get_object_or_404(Sale.objects.select_for_update(), pk=pk, shop__owner=request.user)

    @transaction.atomic
    def post(self, request, pk):
        sale = self.owned_sale(request, pk)
        if not sale.items.filter(product__shop=sale.shop).exists():
            return Response({"detail": "This sale has no receipt items."}, status=status.HTTP_400_BAD_REQUEST)
        token = token_urlsafe(32)
        expires_at = timezone.now() + SHARE_LIFETIME
        ReceiptShare.objects.update_or_create(
            sale=sale, defaults={"token_digest": digest(token), "expires_at": expires_at},
        )
        return Response({"token": token, "expires_at": expires_at}, status=status.HTTP_201_CREATED)

    @transaction.atomic
    def delete(self, request, pk):
        sale = self.owned_sale(request, pk)
        ReceiptShare.objects.filter(sale=sale).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(never_cache, name="dispatch")
class PublicReceiptView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def initial(self, request, *args, **kwargs):
        require_secure_transport(request, "Shared receipts require HTTPS.")
        super().initial(request, *args, **kwargs)

    def post(self, request):
        serializer = ReceiptShareToken(data=request.data)
        serializer.is_valid(raise_exception=True)
        sale = get_object_or_404(
            ReceiptDetailView.with_receipt_items(Sale.objects.all()),
            public_share__token_digest=digest(serializer.validated_data["token"]),
            public_share__expires_at__gt=timezone.now(),
        )
        return Response(ReceiptSerializer(sale).data)
