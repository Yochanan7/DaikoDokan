from collections import defaultdict
from hashlib import sha256
import json

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Max, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, serializers, status
from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .inventory import restock_locked_product
from .invoice_parsing import MAX_QUANTITY, MAX_ROWS, match_products, normalized, parse_invoice
from .models import InventoryMovement, Product, Shop, SupplierInvoice
from .permissions import IsShopOwnerOrAdmin
from .receipts import ReceiptPagination
from .secure_transport import require_secure_transport
from .serializers import StrictQuantityField


class InvoiceConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This invoice conflicts with a previously processed invoice."


def fingerprint(value):
    encoded = json.dumps(value, cls=DjangoJSONEncoder, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return sha256(encoded).hexdigest()


class CaptureInput(serializers.Serializer):
    capture_id = serializers.UUIDField()
    text = serializers.CharField(max_length=24000, min_length=4)
    script = serializers.ChoiceField(choices=["latin", "devanagari"], default="latin")

    def validate_text(self, value):
        if not any(char.isalnum() for char in value):
            raise serializers.ValidationError("No readable invoice text was found. Retake the image.")
        return value


class ReviewedLine(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    product = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    quantity = StrictQuantityField(min_value=1, max_value=MAX_QUANTITY)
    unit_cost = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    line_total = serializers.DecimalField(max_digits=25, decimal_places=2, min_value=0)
    expected_stock = StrictQuantityField(min_value=0, max_value=MAX_QUANTITY)
    revision = serializers.IntegerField(min_value=0, max_value=2**63 - 1)

    def validate(self, data):
        if data["quantity"] * data["unit_cost"] != data["line_total"]:
            raise serializers.ValidationError("Line total must equal quantity × unit purchase cost.")
        return data


class InvoiceReview(serializers.Serializer):
    supplier = serializers.CharField(max_length=160)
    number = serializers.CharField(max_length=80)
    invoice_date = serializers.DateField()
    total = serializers.DecimalField(max_digits=25, decimal_places=2, min_value=0)
    adjustment = serializers.DecimalField(max_digits=25, decimal_places=2, default=0)
    adjustment_note = serializers.CharField(max_length=180, allow_blank=True, default="")
    lines = ReviewedLine(many=True, allow_empty=False, max_length=MAX_ROWS)

    def validate(self, data):
        if data["adjustment"] and not data["adjustment_note"]:
            raise serializers.ValidationError({"adjustment_note": "Explain the additional charge or discount."})
        if sum(line["line_total"] for line in data["lines"]) + data["adjustment"] != data["total"]:
            raise serializers.ValidationError({"total": "Invoice total must equal the line totals plus the adjustment."})
        return data


class InvoiceSummary(serializers.ModelSerializer):
    supplier = serializers.SerializerMethodField()
    number = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = SupplierInvoice
        fields = ["id", "supplier", "number", "status", "created_at", "confirmed_at"]

    def get_supplier(self, invoice):
        return (invoice.reviewed or invoice.extracted)["supplier"]

    def get_number(self, invoice):
        return (invoice.reviewed or invoice.extracted)["number"]

    def get_status(self, invoice):
        return "confirmed" if invoice.confirmed_at else "review"


def owned_shop(request, shop_id, *, locked=False):
    shops = Shop.objects.filter(owner=request.user)
    if locked:
        shops = shops.select_for_update()
    return get_object_or_404(shops, pk=shop_id)


def current_catalog(shop):
    revisions = InventoryMovement.objects.filter(product_id=OuterRef("pk")).order_by("-pk")
    return list(Product.objects.filter(shop=shop).order_by("name", "pk")
                .annotate(revision=Subquery(revisions.values("pk")[:1]))
                .values("id", "name", "stock_quantity", "revision"))


def detail_payload(invoice, catalog=None):
    result = {
        **InvoiceSummary(invoice).data,
        "uploaded_by": invoice.submitted_by.username,
        "confirmed_by": invoice.confirmed_by.username if invoice.confirmed_by_id else None,
        "reviewed": invoice.reviewed,
        "text": invoice.ocr_text,
    }
    if invoice.confirmed_at:
        return result
    products = current_catalog(invoice.shop) if catalog is None else catalog
    raw = invoice.extracted
    result.update({
        "extracted": {**raw, "lines": match_products(raw["lines"], products)},
        "catalog": [{**entry, "revision": str(entry["revision"] or 0)} for entry in products],
    })
    return result


@method_decorator(never_cache, name="dispatch")
class InvoiceAPIView(APIView):
    parser_classes = [JSONParser]
    permission_classes = [IsAuthenticated, IsShopOwnerOrAdmin]

    def initial(self, request, *args, **kwargs):
        require_secure_transport(request, "Supplier invoices require HTTPS.")
        super().initial(request, *args, **kwargs)


class InvoiceListView(InvoiceAPIView, generics.ListAPIView):
    serializer_class = InvoiceSummary
    pagination_class = ReceiptPagination

    def get_queryset(self):
        shop = owned_shop(self.request, self.kwargs["shop_id"])
        return SupplierInvoice.objects.filter(shop=shop).order_by("-id")

    @transaction.atomic
    def post(self, request, shop_id):
        shop = owned_shop(request, shop_id, locked=True)
        serializer = CaptureInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        source_digest = fingerprint(normalized(data["text"]))
        invoices = SupplierInvoice.objects.filter(shop=shop)
        reference = invoices.filter(capture_id=data["capture_id"]).first()
        if reference and reference.source_digest != source_digest:
            raise InvoiceConflict("This capture reference already uploaded different invoice text.")
        existing = reference or invoices.filter(source_digest=source_digest).first()
        if existing:
            return Response({**InvoiceSummary(existing).data, "duplicate": True})

        extracted = parse_invoice(data["text"], timezone.localdate())
        extracted["script"] = data["script"]
        invoice = SupplierInvoice.objects.create(
            shop=shop, capture_id=data["capture_id"], submitted_by=request.user,
            ocr_text=data["text"], source_digest=source_digest, extracted=extracted,
        )
        return Response(InvoiceSummary(invoice).data, status=status.HTTP_201_CREATED)


class InvoiceDetailView(InvoiceAPIView):
    def get(self, request, shop_id, pk):
        shop = owned_shop(request, shop_id)
        invoice = get_object_or_404(
            SupplierInvoice.objects.select_related("submitted_by", "confirmed_by"), shop=shop, pk=pk,
        )
        return Response(detail_payload(invoice))


class ConfirmInvoiceView(InvoiceAPIView):
    @transaction.atomic
    def post(self, request, shop_id, pk):
        shop = owned_shop(request, shop_id, locked=True)
        invoice = get_object_or_404(SupplierInvoice.objects.select_for_update(), shop=shop, pk=pk)
        serializer = InvoiceReview(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = serializer.validated_data
        review_digest = fingerprint(review)
        if invoice.confirmed_at:
            if invoice.review_digest != review_digest:
                raise InvoiceConflict("This invoice has already been confirmed and cannot be changed.")
            return Response(detail_payload(invoice))

        identity = fingerprint([normalized(review["supplier"]), normalized(review["number"])])
        if SupplierInvoice.objects.filter(shop=shop, invoice_identity=identity).exists():
            raise InvoiceConflict("This supplier invoice number has already been confirmed in this shop.")

        lines = review["lines"]
        incoming = defaultdict(int)
        for line in lines:
            incoming[line["product"]] += line["quantity"]
        products = {
            product.pk: product
            for product in Product.objects.select_for_update().filter(shop=shop, id__in=incoming).order_by("pk")
        }
        if len(products) != len(incoming):
            raise serializers.ValidationError({"lines": "Choose products belonging to this shop."})
        revisions = dict(
            InventoryMovement.objects.filter(product_id__in=products)
            .order_by().values("product_id").annotate(revision=Max("pk")).values_list("product_id", "revision"),
        )
        snapshot = {}
        for line in lines:
            pk = line["product"]
            product = products[pk]
            current = product.stock_quantity
            if current is None:
                raise serializers.ValidationError({"lines": f"Initialize inventory for {product.name} before confirming."})
            if current != line["expected_stock"] or revisions.get(pk, 0) != line["revision"]:
                raise InvoiceConflict("Stock changed after review. Refresh stock and review the expected balances again.")
            snapshot[pk] = current

        try:
            for pk, product in products.items():
                restock_locked_product(product, incoming[pk], supplier_invoice=invoice)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"lines": error.messages}) from error

        invoice.reviewed = json.loads(json.dumps({
            **review,
            "lines": [{
                **line, "catalog_name": products[line["product"]].name,
                "previous_stock": snapshot[line["product"]],
                "new_stock": products[line["product"]].stock_quantity,
            } for line in lines],
        }, cls=DjangoJSONEncoder))
        invoice.invoice_identity = identity
        invoice.review_digest = review_digest
        invoice.confirmed_at = timezone.now()
        invoice.confirmed_by = request.user
        invoice.save(update_fields=["reviewed", "invoice_identity", "review_digest", "confirmed_at", "confirmed_by"])
        return Response(detail_payload(invoice))
