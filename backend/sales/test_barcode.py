from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework.test import APITestCase
from .models import InventoryMovement, Product, Sale, Shop


class BarcodeAPITest(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.owner = users.objects.create_user(username="barcode_owner", password="test-password")
        self.other = users.objects.create_user(username="barcode_other", password="test-password")
        owners, _ = Group.objects.get_or_create(name="Shop Owner")
        owners.user_set.add(self.owner, self.other)
        self.shop = Shop.objects.create(owner=self.owner, name="Shop A", address="Itahari")
        self.second = Shop.objects.create(owner=self.owner, name="Shop B", address="Itahari")
        self.foreign = Shop.objects.create(owner=self.other, name="Shop C", address="Itahari")
        self.client.force_authenticate(self.owner)

    def create(self, shop, barcode=None):
        return self.client.post(reverse("product-list"), {
            "shop": shop.pk, "name": "Test product", "price": "25.00", "barcode": barcode,
        }, format="json")

    def lookup(self, shop, barcode):
        return self.client.get(reverse("product-barcode"), {"shop": shop.pk, "barcode": barcode})

    def test_register_and_lookup_preserves_leading_zeros(self):
        response = self.create(self.shop, " 001234 ")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["barcode"], "001234")
        found = self.lookup(self.shop, "001234")
        self.assertEqual(found.status_code, 200)
        self.assertEqual(found.data["id"], response.data["id"])

    def test_unique_per_shop_and_optional(self):
        self.assertEqual(self.create(self.shop, "123").status_code, 201)
        self.assertEqual(self.create(self.shop, "123").status_code, 400)
        self.assertEqual(self.create(self.second, "123").status_code, 201)
        self.assertEqual(self.create(self.shop, "").status_code, 201)
        self.assertEqual(self.create(self.shop, None).status_code, 201)
        self.assertEqual(self.client.post(reverse("product-list"), {
            "shop": self.shop.pk, "name": "No barcode", "price": "10.00",
        }, format="json").status_code, 201)

    def test_database_enforces_uniqueness_and_lookup_is_case_sensitive(self):
        upper = self.create(self.shop, "CodeA")
        lower = self.create(self.shop, "Codea")
        self.assertEqual(upper.status_code, 201, upper.data)
        self.assertEqual(lower.status_code, 201, lower.data)
        self.assertEqual(self.lookup(self.shop, "CodeA").data["id"], upper.data["id"])
        self.assertEqual(self.lookup(self.shop, "Codea").data["id"], lower.data["id"])
        self.assertEqual(self.lookup(self.shop, "codea").status_code, 404)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(shop=self.shop, name="Duplicate", price="25.00", barcode="CodeA")

    def test_update_and_clear(self):
        a = self.create(self.shop, "111").data
        b = self.create(self.shop, "222").data
        url = reverse("product-detail", args=[b["id"]])
        self.assertEqual(self.client.patch(url, {"barcode": a["barcode"]}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"barcode": "333"}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(url, {"barcode": ""}, format="json").status_code, 200)
        self.assertIsNone(Product.objects.get(pk=b["id"]).barcode)

    def test_unknown_foreign_and_unauthenticated(self):
        Product.objects.create(shop=self.foreign, name="Hidden", price="10.00", barcode="123")
        self.assertEqual(self.lookup(self.foreign, "123").status_code, 404)
        self.assertEqual(self.create(self.foreign, "456").status_code, 400)
        self.assertEqual(self.lookup(self.shop, "123").status_code, 404)
        self.assertEqual(self.lookup(self.shop, "").status_code, 400)
        self.client.force_authenticate(user=None)
        self.assertIn(self.lookup(self.shop, "123").status_code, (401, 403))

    def test_scanned_sale_uses_existing_inventory_service(self):
        created = self.create(self.shop, "001").data
        product_id = self.lookup(self.shop, "001").data["id"]
        self.assertEqual(product_id, created["id"])
        opening = self.client.post(reverse("inventory-initialize", args=[product_id]), {"quantity": 5}, format="json")
        self.assertEqual(opening.status_code, 200, opening.data)
        self.assertEqual(Sale.objects.count(), 0)
        self.assertEqual(Product.objects.get(pk=product_id).stock_quantity, 5)
        sale = self.client.post(reverse("sale-list"), {"shop": self.shop.pk, "items": [{"product": product_id, "quantity": 2}]}, format="json")
        self.assertEqual(sale.status_code, 201, sale.data)
        self.assertEqual(Product.objects.get(pk=product_id).stock_quantity, 3)
        self.assertEqual(InventoryMovement.objects.filter(product_id=product_id).count(), 2)
