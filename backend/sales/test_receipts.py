from datetime import datetime
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APITestCase

from .inventory import initialize_stock
from .models import InventoryMovement, Product, Sale, SaleItem, Shop
from .receipts import KATHMANDU


class ReceiptAPITest(APITestCase):
    def setUp(self):
        users = get_user_model()
        owners, _ = Group.objects.get_or_create(name="Shop Owner")
        self.owner = users.objects.create_user(username="receipt_owner")
        self.other = users.objects.create_user(username="other_receipt_owner")
        owners.user_set.add(self.owner, self.other)
        self.shop = Shop.objects.create(owner=self.owner, name="दाइको दोकान", address="Itahari")
        self.foreign = Shop.objects.create(owner=self.other, name="Other shop", address="Itahari")
        self.product = Product.objects.create(shop=self.shop, name="ताजा दूध", price="25.50")
        self.client.force_authenticate(self.owner)

    def create_sale(self, sold_at):
        sale = Sale.objects.create(sold_at=sold_at, shop=self.shop)
        SaleItem.objects.create(sale=sale, product=self.product, quantity=3, unit_price=Decimal("20.25"))
        return sale

    def list(self, **params):
        return self.client.get(reverse("receipt-list"), {"shop": self.shop.id, **params})

    def detail(self, sale):
        return self.client.get(reverse("receipt-detail", args=[sale.id]))

    def ids(self, **params):
        response = self.list(**params)
        self.assertEqual(response.status_code, 200, response.data)
        return [row["id"] for row in response.data["results"]]

    def test_historical_receipt_uses_saved_price_and_kathmandu_time(self):
        sale = self.create_sale(datetime(2026, 12, 10, 1, 15, tzinfo=KATHMANDU))
        Product.objects.filter(pk=self.product.pk).update(price="99.99")
        response = self.detail(sale)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("no-store", response["Cache-Control"])
        receipt = response.data
        self.assertEqual(receipt["id"], str(sale.id))
        self.assertEqual(receipt["shop_name"], "दाइको दोकान")
        self.assertEqual(receipt["sold_at"], "2026-12-10T01:15:00+05:45")
        self.assertEqual(receipt["total"], "60.75")
        self.assertEqual(receipt["items"], [
            {"name": "ताजा दूध", "quantity": 3, "unit_price": "20.25", "total": "60.75"},
        ])
        history = self.list(number=f"#{sale.id}")
        self.assertEqual(history.data["results"][0]["total"], "60.75")
        self.assertEqual(self.ids(number="90000"), [])

    def test_period_and_hour_filters_use_kathmandu_calendar(self):
        def at(month, day, hour, minute):
            return self.create_sale(datetime(2026, month, day, hour, minute, tzinfo=KATHMANDU))

        morning = at(12, 10, 0, 15)
        start = at(12, 10, 14, 30)
        end = at(12, 10, 15, 0)
        yesterday = at(12, 9, 23, 50)
        monday = at(12, 7, 10, 0)
        sunday = at(12, 6, 12, 0)
        last_month = at(11, 30, 12, 0)

        with patch("sales.receipts.timezone.localdate", return_value=datetime(2026, 12, 10).date()):
            self.assertEqual(self.ids(period="today"), [str(end.id), str(start.id), str(morning.id)])
            self.assertEqual(self.ids(period="yesterday"), [str(yesterday.id)])
            self.assertEqual(len(self.ids(period="week")), 5)
            self.assertEqual(len(self.ids(period="month")), 6)
            self.assertEqual(len(self.ids()), 7)
            self.assertEqual(self.ids(period="today", start_time="14:30", end_time="15:00"), [str(start.id)])
            self.assertEqual(self.ids(start_time="23:00", end_time="01:00"), [str(morning.id), str(yesterday.id)])
            self.assertEqual(
                self.ids(period="custom", start_date="2026-12-06", end_date="2026-12-07"),
                [str(monday.id), str(sunday.id)],
            )
            self.assertIn(str(last_month.id), self.ids())

        self.assertEqual(self.list(period="custom", start_date="2026-12-10").status_code, 400)
        self.assertEqual(self.list(period="custom", start_date="2026-12-10", end_date="2026-12-07").status_code, 400)
        self.assertEqual(self.list(start_time="14:30").status_code, 400)
        self.assertEqual(self.list(start_time="14:30", end_time="14:30").status_code, 400)

    def test_receipts_only_accessible_to_shop_owner(self):
        sale = self.create_sale(datetime(2026, 12, 10, tzinfo=KATHMANDU))
        foreign_sale = Sale.objects.create(shop=self.foreign)
        foreign_list = self.client.get(reverse("receipt-list"), {"shop": self.foreign.id})
        self.assertEqual(foreign_list.status_code, 404)
        self.assertEqual(self.detail(foreign_sale).status_code, 404)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.detail(sale).status_code, 404)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.detail(sale).status_code, 403)

    def test_confirmation_retry_returns_one_sale_and_one_deduction(self):
        initialize_stock(self.owner, self.product.id, 3)
        body = {
            "shop": self.shop.id,
            "checkout_id": str(uuid4()),
            "items": [{"product": self.product.id, "quantity": 3}],
        }
        url = reverse("sale-list")
        first = self.client.post(url, body, format="json")
        self.assertEqual(first.status_code, 201, first.data)
        replay = self.client.post(url, body, format="json")
        self.assertEqual(replay.status_code, 201, replay.data)
        self.assertEqual(replay.data, first.data)
        body["items"][0]["quantity"] = 1
        conflict = self.client.post(url, body, format="json")
        self.assertEqual(conflict.status_code, 409, conflict.data)
        self.assertEqual(Sale.objects.count(), 1)
        self.assertEqual(InventoryMovement.objects.filter(movement_type="sale").count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 0)
        self.assertEqual(self.ids(), [str(first.data["id"])])

    def test_public_receipt_token_scope_rotation_expiry_and_revocation(self):
        from django.utils import timezone

        from .models import ReceiptShare

        sale = self.create_sale(datetime(2026, 12, 10, 1, 15, tzinfo=KATHMANDU))
        url = reverse("receipt-share", args=[sale.pk])
        public = reverse("public-receipt")
        created = self.client.post(url, {}, format="json", secure=True)
        self.assertEqual(created.status_code, 201, created.data)
        first = created.data["token"]
        self.assertNotEqual(ReceiptShare.objects.get(sale=sale).token_digest, first)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(url, {}, format="json", secure=True).status_code, 404)
        self.assertEqual(self.client.delete(url, secure=True).status_code, 404)
        self.client.force_authenticate(user=None)
        result = self.client.post(public, {"token": first}, format="json", secure=True)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result["Cache-Control"])
        self.assertEqual(set(result.data), {"id", "shop_name", "sold_at", "items", "total"})
        self.assertEqual(result.data["id"], str(sale.pk))
        self.assertEqual(self.client.post(public, {"token": str(sale.pk)}, format="json", secure=True).status_code, 400)
        self.assertEqual(self.client.post(public, {"token": first}, format="json", REMOTE_ADDR="192.0.2.2").status_code, 403)
        self.client.force_authenticate(self.owner)
        second = self.client.post(url, {}, format="json", secure=True).data["token"]
        self.assertNotEqual(second, first)
        self.assertEqual(self.client.post(public, {"token": first}, format="json", secure=True).status_code, 404)
        ReceiptShare.objects.filter(sale=sale).update(expires_at=timezone.now())
        self.assertEqual(self.client.post(public, {"token": second}, format="json", secure=True).status_code, 404)
        third = self.client.post(url, {}, format="json", secure=True).data["token"]
        self.assertEqual(self.client.delete(url, secure=True).status_code, 204)
        self.assertEqual(self.client.post(public, {"token": third}, format="json", secure=True).status_code, 404)

    def test_renaming_catalog_and_shop_preserves_private_and_shared_receipts(self):
        sale = self.create_sale(datetime(2026, 12, 10, tzinfo=KATHMANDU))
        share = self.client.post(reverse("receipt-share", args=[sale.id]), {}, format="json", secure=True)
        Shop.objects.filter(pk=self.shop.pk).update(name="New shop")
        Product.objects.filter(pk=self.product.pk).update(name="Different product")
        private = self.detail(sale)
        public = self.client.post(
            reverse("public-receipt"), {"token": share.data["token"]}, format="json", secure=True,
        )
        for response in (private, public):
            self.assertEqual(response.data["shop_name"], "दाइको दोकान")
            self.assertEqual(response.data["items"][0]["name"], "ताजा दूध")

    def test_stale_price_requires_review_before_stock_or_sale_changes(self):
        initialize_stock(self.owner, self.product.pk, 4)
        line = {"product": self.product.pk, "quantity": 2, "expected_unit_price": "25.49"}
        body = {"shop": self.shop.pk, "checkout_id": str(uuid4()), "items": [line]}
        url = reverse("sale-list")
        rejected = self.client.post(url, body, format="json")
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(rejected.data["code"], "price_changed")
        self.assertFalse(Sale.objects.exists())
        self.assertFalse(InventoryMovement.objects.filter(movement_type="sale").exists())
        line["expected_unit_price"] = "25.50"
        sale = self.client.post(url, body, format="json")
        self.assertEqual(sale.status_code, 201)
        Product.objects.filter(pk=self.product.pk).update(price="30.00")
        self.assertEqual(self.client.post(url, body, format="json").data, sale.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)
        self.assertEqual(self.list().data["results"][0]["total"], "51.00")
