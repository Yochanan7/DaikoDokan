from datetime import timedelta
from hashlib import sha256
from secrets import compare_digest, token_urlsafe

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Product, ScannerEvent, ScannerPairing, Shop
from .permissions import IsShopOwnerOrAdmin
from .secure_transport import require_secure_transport
from .serializers import ProductSerializer

CLAIM_TTL = timedelta(minutes=5)
PAIRING_TTL = timedelta(hours=4)
ONLINE_WINDOW = timedelta(seconds=35)
MAX_EVENTS = 5000
BATCH_SIZE = 50
TOKEN_PATTERN = r"\A[A-Za-z0-9_-]{43}\Z"


class PairingInactive(APIException):
    status_code = status.HTTP_410_GONE
    default_detail = "This scanner session has ended. Pair again."


class ScannerConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This scan conflicts with an existing event."


class PairingCreateSerializer(serializers.Serializer):
    shop = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class PairingCursorSerializer(serializers.Serializer):
    after = serializers.IntegerField(min_value=0, max_value=2**63 - 1, default=0)


class ScannerClaimSerializer(serializers.Serializer):
    device_token = serializers.RegexField(TOKEN_PATTERN, trim_whitespace=False, max_length=43)


class ScannerEventSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    barcode = serializers.CharField(max_length=64)

    def to_internal_value(self, data):
        if isinstance(data, dict) and "barcode" in data and not isinstance(data["barcode"], str):
            raise serializers.ValidationError({"barcode": "Send the barcode as text."})
        return super().to_internal_value(data)


def digest(token):
    return sha256(token.encode("utf-8")).hexdigest()


def close_session_pairings(sender, request, user, **kwargs):
    if request is None or user is None or not request.session.session_key:
        return
    ScannerPairing.objects.filter(
        user=user, closed_at__isnull=True,
        session_digest__in=["", digest(request.session.session_key)],
    ).update(closed_at=timezone.now())


def allowed_shops(user):
    return Shop.objects.all() if user.is_superuser else Shop.objects.filter(owner=user)


def pairing_status(pairing, now):
    if pairing.closed_at is not None:
        return "closed"
    if pairing.expires_at <= now:
        return "expired"
    if not pairing.device_digest:
        return "waiting"
    return "connected" if now - pairing.last_seen_at < ONLINE_WINDOW else "offline"


@method_decorator(never_cache, name="dispatch")
class ScannerAPIView(APIView):
    def initial(self, request, *args, **kwargs):
        require_secure_transport(request, "Scanner pairing requires HTTPS.")
        super().initial(request, *args, **kwargs)


class WebScannerView(ScannerAPIView):
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def owned_pairings(self, request):
        return ScannerPairing.objects.filter(user=request.user, shop__in=allowed_shops(request.user))


class ScannerPairingCreateView(WebScannerView):
    def post(self, request):
        serializer = PairingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shop = get_object_or_404(allowed_shops(request.user), pk=serializer.validated_data["shop"])
        secret = token_urlsafe(32)
        pairing = ScannerPairing.objects.create(
            user=request.user,
            shop=shop,
            session_digest=digest(request.session.session_key or ""),
            claim_digest=digest(secret),
            expires_at=timezone.now() + CLAIM_TTL,
        )
        return Response({
            "id": pairing.id,
            "claim_token": secret,
            "expires_at": pairing.expires_at,
        }, status=status.HTTP_201_CREATED)


class ScannerPairingDetailView(WebScannerView):
    def get(self, request, pairing_id):
        pairing = get_object_or_404(self.owned_pairings(request), pk=pairing_id)
        serializer = PairingCursorSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        after = serializer.validated_data["after"]
        scan_rows = list(pairing.events.filter(id__gt=after).order_by("id")[:BATCH_SIZE + 1])
        events = scan_rows[:BATCH_SIZE]
        products = Product.objects.filter(shop_id=pairing.shop_id, barcode__in={event.barcode for event in events})
        products_by_barcode = {product.barcode: product for product in products}
        return Response({
            "status": pairing_status(pairing, timezone.now()),
            "has_more": len(scan_rows) > BATCH_SIZE,
            "events": [{
                "id": str(event.id),
                "barcode": event.barcode,
                "product": ProductSerializer(products_by_barcode[event.barcode]).data
                if event.barcode in products_by_barcode else None,
            } for event in events],
        })

    @transaction.atomic
    def delete(self, request, pairing_id):
        pairing = get_object_or_404(self.owned_pairings(request).select_for_update(), pk=pairing_id)
        if pairing.closed_at is None:
            pairing.closed_at = timezone.now()
            pairing.save(update_fields=["closed_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class MobileScannerView(ScannerAPIView):
    # Mobile requests authenticate solely with the credential for this session.
    authentication_classes = []
    permission_classes = [AllowAny]

    def credential_digest(self, request):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or len(token) != 43 or not token.isascii():
            raise NotFound("Invalid scanner credentials.")
        return digest(token)

    def locked_pairing(self, pairing_id):
        return get_object_or_404(ScannerPairing.objects.select_for_update(), pk=pairing_id)

    def require_active(self, pairing, now):
        user = pairing.user
        if (
            pairing_status(pairing, now) in {"closed", "expired"}
            or not user.is_active
            or (
                not user.is_superuser
                and (pairing.shop.owner_id != user.id or not user.groups.filter(name="Shop Owner").exists())
            )
        ):
            raise PairingInactive()

    def require_device(self, request, pairing_id):
        key = self.credential_digest(request)
        pairing = self.locked_pairing(pairing_id)
        if not compare_digest(key, pairing.device_digest):
            raise NotFound("Invalid scanner credentials.")
        now = timezone.now()
        self.require_active(pairing, now)
        return pairing, now


class ScannerClaimView(MobileScannerView):
    @transaction.atomic
    def post(self, request, pairing_id):
        key = self.credential_digest(request)
        serializer = ScannerClaimSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device = digest(serializer.validated_data["device_token"])
        pairing = self.locked_pairing(pairing_id)
        now = timezone.now()
        if compare_digest(key, pairing.claim_digest) and not compare_digest(key, device):
            self.require_active(pairing, now)
            pairing.claim_digest = ""
            pairing.device_digest = device
            pairing.expires_at = now + PAIRING_TTL
        elif compare_digest(key, device) and compare_digest(device, pairing.device_digest):
            # A scanner that lost the claim response may prove it holds the device token.
            self.require_active(pairing, now)
        else:
            raise NotFound("Invalid scanner credentials.")
        pairing.last_seen_at = now
        pairing.save(update_fields=["claim_digest", "device_digest", "expires_at", "last_seen_at"])
        return Response({"expires_at": pairing.expires_at, "shop_name": pairing.shop.name})


class ScannerHeartbeatView(MobileScannerView):
    @transaction.atomic
    def post(self, request, pairing_id):
        pairing, now = self.require_device(request, pairing_id)
        pairing.last_seen_at = now
        pairing.save(update_fields=["last_seen_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ScannerDisconnectView(MobileScannerView):
    @transaction.atomic
    def post(self, request, pairing_id):
        pairing, now = self.require_device(request, pairing_id)
        pairing.closed_at = now
        pairing.save(update_fields=["closed_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ScannerEventView(MobileScannerView):
    @transaction.atomic
    def post(self, request, pairing_id):
        pairing, now = self.require_device(request, pairing_id)
        serializer = ScannerEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event_id = serializer.validated_data["event_id"]
        barcode = serializer.validated_data["barcode"]
        event = pairing.events.filter(event_id=event_id).first()
        if event and event.barcode != barcode:
            raise ScannerConflict()
        created = event is None
        if created:
            if pairing.events.count() >= MAX_EVENTS:
                raise ScannerConflict("This scanner session is full. Pair again to continue scanning.")
            event = pairing.events.create(event_id=event_id, barcode=barcode)
        pairing.last_seen_at = now
        pairing.save(update_fields=["last_seen_at"])
        return Response({"id": str(event.id)}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
