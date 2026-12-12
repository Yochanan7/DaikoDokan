from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connections
from django.test import SimpleTestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from .inventory import initialize_stock, restock_product
from .invoice_parsing import MAX_QUANTITY, match_products, parse_invoice
from .models import InventoryMovement, Product, Shop, SupplierInvoice

INVOICE_TEXT = """Supplier: Mountain Dairy
Invoice No: MD-2026/010    Invoice Date: 10/12/2026
Product description    Qty    Unit Price    Amount
Fresh Milk    3    NPR 40.25    120.75
Black Tea    2    25.00    50.00
Rice    1    40.00    40.00
Subtotal    210.75
Discount: 10.00
Grand Total: NPR 200.75"""


class InvoiceParsingTests(SimpleTestCase):
    def test_printed_invoice_and_catalog_matching(self):
        parsed = parse_invoice(INVOICE_TEXT, date(2026, 12, 10))
        self.assertEqual(parsed["supplier"], "Mountain Dairy")
        self.assertEqual(parsed["number"], "MD-2026/010")
        self.assertEqual(parsed["invoice_date"], "2026-12-10")
        self.assertEqual(parsed["total"], "200.75")
        self.assertEqual(parsed["adjustment"], "-10.00")
        self.assertEqual(parsed["lines"][0], {
            "name": "Fresh Milk", "quantity": 3, "unit_cost": "40.25", "line_total": "120.75",
        })
        products = [{"id": 1, "name": "Fresh-Milk"}, {"id": 2, "name": "Black Teas"}]
        result = match_products(parsed["lines"], products)
        self.assertEqual([(row["match"], row["product"]) for row in result], [
            ("matched", 1), ("uncertain", None), ("unmatched", None),
        ])
        result = match_products(parsed["lines"][:1], [*products, {"id": 3, "name": "Fresh Milk"}])
        self.assertEqual(result[0]["match"], "uncertain")
        self.assertEqual(result[0]["candidates"], [1, 3])

    def test_unreadable_rows_and_incorrect_totals_require_review(self):
        text = "Invoice\nItem Qty Amount\nMilk only\nMilk 2.5 20.00 50.00\nTotal 45.00"
        result = parse_invoice(text, date(2026, 12, 10))
        self.assertEqual(result["lines"][0]["quantity"], "")
        self.assertEqual(result["invoice_date"], "")
        self.assertTrue(any("not parsed" in warning for warning in result["warnings"]))
        self.assertTrue(any("do not add up" in warning for warning in result["warnings"]))

    def test_nepali_labels_and_digits_are_not_treated_as_bikram_sambat_conversion(self):
        parsed = parse_invoice(
            "आपूर्तिकर्ता: दुग्ध सहकारी\nबिल नं: १२३\nमिति: २०८३/०८/२५\nताजा दूध २ ५०.५० १०१.००\nकुल जम्मा: १०१.००",
            date(2026, 12, 10),
        )
        self.assertEqual(parsed["supplier"], "दुग्ध सहकारी")
        self.assertEqual(parsed["number"], "123")
        self.assertEqual(parsed["invoice_date"], "")
        self.assertEqual(parsed["lines"][0]["name"], "ताजा दूध")
        self.assertEqual(parsed["total"], "101.00")


class SupplierInvoiceAPITests(APITestCase):
    def setUp(self):
        owners, _ = Group.objects.get_or_create(name="Shop Owner")
        users = get_user_model()
        self.owner = users.objects.create_user(username="invoice_owner")
        self.other = users.objects.create_user(username="invoice_foreign")
        owners.user_set.add(self.owner, self.other)
        self.shop = Shop.objects.create(owner=self.owner, name="Main", address="Itahari")
        self.foreign = Shop.objects.create(owner=self.other, name="Other", address="Itahari")
        self.milk = Product.objects.create(shop=self.shop, name="Fresh Milk", price="75.00")
        self.tea = Product.objects.create(shop=self.shop, name="Black Tea", price="50.00")
        self.hidden = Product.objects.create(shop=self.foreign, name="Rice", price="200.00")
        initialize_stock(self.owner, self.milk.pk, 5)
        initialize_stock(self.owner, self.tea.pk, 10)
        self.client.force_authenticate(self.owner)

    def path(self, action, invoice=None, shop=None):
        kwargs = {"shop_id": (shop or self.shop).pk}
        if invoice is not None:
            kwargs["pk"] = invoice
        return reverse(f"invoice-{action}", kwargs=kwargs)

    def upload(self, *, client=None, text=INVOICE_TEXT, capture_id=None, shop=None, **request):
        return (client or self.client).post(
            self.path("list", shop=shop), {"text": text, "capture_id": str(capture_id or uuid4())},
            format="json", **({"secure": True} | request),
        )

    def row(self, product, quantity=3, *, cost="40.25", total="120.75"):
        product.refresh_from_db()
        return {"product": product.pk, "name": product.name, "quantity": quantity, "unit_cost": cost,
                "line_total": total, "expected_stock": product.stock_quantity,
                "revision": str(product.inventory_movements.latest("pk").pk)}

    def review(self, **overrides):
        return {
            "supplier": "Mountain Dairy", "number": "MD-2026/010",
            "invoice_date": "2026-12-10", "total": "120.75",
            "adjustment": "0.00", "adjustment_note": "", "lines": [self.row(self.milk)],
            **overrides,
        }

    def confirm(self, invoice, payload, client=None):
        return (client or self.client).post(self.path("confirm", invoice), payload, format="json", secure=True)

    def test_mobile_capture_is_visible_to_separate_web_client_before_explicit_confirmation(self):
        mobile = APIClient()
        mobile.force_authenticate(self.owner)
        captured = self.upload(client=mobile)
        self.assertEqual(captured.status_code, 201, captured.data)
        invoice_id = captured.data["id"]
        self.assertEqual(self.client.get(self.path("list"), secure=True).data["results"][0]["id"], invoice_id)
        detail = self.client.get(self.path("detail", invoice_id), secure=True).data
        self.assertEqual(detail["extracted"]["lines"][0]["product"], self.milk.pk)
        self.assertEqual(detail["extracted"]["lines"][2]["match"], "unmatched")
        self.assertEqual({product["id"] for product in detail["catalog"]}, {self.milk.pk, self.tea.pk})
        self.assertFalse(InventoryMovement.objects.filter(supplier_invoice_id=invoice_id).exists())
        payload = self.review()
        confirmed = self.confirm(invoice_id, payload)
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        self.assertEqual(confirmed.data["status"], "confirmed")
        self.assertEqual(confirmed.data["reviewed"]["lines"][0]["unit_cost"], "40.25")
        self.assertEqual(self.confirm(invoice_id, payload).data, confirmed.data)
        self.milk.refresh_from_db()
        self.assertEqual(self.milk.stock_quantity, 8)
        self.assertEqual(str(self.milk.price), "75.00")
        self.assertEqual(self.milk.inventory_movements.get(supplier_invoice_id=invoice_id).quantity_change, 3)

    def test_duplicate_capture_source_and_semantic_invoice_number(self):
        capture = uuid4()
        first = self.upload(capture_id=capture)
        invoice_id = first.data["id"]
        self.assertEqual(self.upload(capture_id=capture).data["id"], invoice_id)
        self.assertTrue(self.upload(text=INVOICE_TEXT.lower()).data["duplicate"])
        self.assertEqual(self.upload(capture_id=capture, text=INVOICE_TEXT + "\nChanged").status_code, 409)
        other = self.upload(text=INVOICE_TEXT + "\nAnother scan")
        self.assertEqual(other.status_code, 201)
        self.assertEqual(self.confirm(invoice_id, self.review()).status_code, 200)
        duplicate = self.confirm(other.data["id"], self.review(supplier=" mountain  dairy ", number="md-2026/010"))
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(InventoryMovement.objects.filter(supplier_invoice__isnull=False).count(), 1)

    def test_invalid_quantities_cost_totals_and_cross_shop_are_rejected(self):
        self.assertEqual(self.upload(secure=False, REMOTE_ADDR="192.0.2.2").status_code, 403)
        self.assertEqual(self.upload(shop=self.foreign).status_code, 404)
        invoice = self.upload().data["id"]
        for invalid in ({"quantity": 0}, {"quantity": "3"}, {"unit_cost": "-0.01"}, {"line_total": "9.90"}):
            result = self.confirm(invoice, self.review(lines=[{**self.row(self.milk), **invalid}]))
            self.assertEqual(result.status_code, 400, result.data)
        self.assertEqual(self.confirm(invoice, self.review(total="121.00")).status_code, 400)
        self.assertEqual(self.confirm(invoice, self.review(lines=[{**self.row(self.milk), "product": self.hidden.pk}])).status_code, 400)
        actor = APIClient()
        self.assertIn(actor.get(self.path("detail", invoice), secure=True).status_code, (401, 403))
        actor.force_authenticate(self.other)
        self.assertEqual(actor.get(self.path("detail", invoice), secure=True).status_code, 404)
        self.assertEqual(self.confirm(invoice, self.review(), client=actor).status_code, 404)
        self.assertFalse(InventoryMovement.objects.filter(supplier_invoice_id=invoice).exists())

    def test_stale_stock_requires_refresh_and_late_failure_rolls_back_all_lines(self):
        invoice = self.upload().data["id"]
        stale = self.review()
        restock_product(self.owner, self.milk.pk, 1)
        self.assertEqual(self.confirm(invoice, stale).status_code, 409)
        Product.objects.filter(pk=self.tea.pk).update(stock_quantity=MAX_QUANTITY)
        rows = [self.row(self.milk), self.row(self.tea)]
        failed = self.confirm(invoice, self.review(lines=rows, total="241.50"))
        self.assertEqual(failed.status_code, 400, failed.data)
        self.milk.refresh_from_db()
        self.assertEqual(self.milk.stock_quantity, 6)
        self.assertFalse(InventoryMovement.objects.filter(supplier_invoice_id=invoice).exists())
        self.assertIsNone(SupplierInvoice.objects.get(pk=invoice).confirmed_at)


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentInvoiceTests(TransactionTestCase):
    def test_parallel_confirmations_cannot_both_commit_against_the_same_balance(self):
        owner = get_user_model().objects.create_user(username="invoice_concurrent")
        group, _ = Group.objects.get_or_create(name="Shop Owner")
        owner.groups.add(group)
        shop = Shop.objects.create(owner=owner, name="Concurrent", address="Itahari")
        product = Product.objects.create(shop=shop, name="Milk", price="25.00")
        initialize_stock(owner, product.pk, 5)
        revision = product.inventory_movements.latest("pk").pk
        client = APIClient()
        client.force_authenticate(owner)
        ids = []
        for number in ("A-1", "A-2"):
            result = client.post(reverse("invoice-list", args=[shop.pk]), {
                "capture_id": str(uuid4()),
                "text": f"Supplier: Dairy\nInvoice No: {number}\nMilk 1 20.00 20.00",
            }, format="json", secure=True)
            self.assertEqual(result.status_code, 201, result.data)
            ids.append(result.data["id"])

        barrier = Barrier(2, timeout=8)

        def confirm(invoice_id, number):
            actor = APIClient()
            actor.force_authenticate(owner)
            try:
                barrier.wait()
                result = actor.post(reverse("invoice-confirm", args=[shop.pk, invoice_id]), {
                    "supplier": "Dairy", "number": number, "invoice_date": "2026-12-10", "total": "20.00",
                    "lines": [{"product": product.pk, "name": "Milk", "quantity": 1,
                               "unit_cost": "20.00", "line_total": "20.00",
                               "expected_stock": 5, "revision": revision}],
                }, format="json", secure=True)
                return result.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(confirm, ids, ("A-1", "A-2")))
        self.assertEqual(sorted(results), [200, 409])
        product.refresh_from_db()
        self.assertEqual(product.stock_quantity, 6)
        self.assertEqual(product.inventory_movements.filter(supplier_invoice__isnull=False).count(), 1)
