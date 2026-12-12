from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APITestCase

from .inventory import initialize_stock
from .models import InventoryMovement, Product, Shop


class MobileInventoryTests(APITestCase):
    def setUp(self):
        users = get_user_model()
        self.owner = users.objects.create_user(username="companion_owner")
        self.other = users.objects.create_user(username="companion_other")
        group, _ = Group.objects.get_or_create(name="Shop Owner")
        group.user_set.add(self.owner, self.other)
        self.shop = Shop.objects.create(name="Checkout", owner=self.owner, address="Itahari")
        self.foreign = Shop.objects.create(name="Foreign", owner=self.other, address="Itahari")
        self.product = Product.objects.create(name="Rice", price="1.25", shop=self.shop, barcode="0007")
        initialize_stock(self.owner, self.product.pk, 5)
        self.client.force_authenticate(self.owner)

    def test_restock_retry_and_cross_shop_denial(self):
        url = reverse("inventory-restock", args=[self.product.pk])
        body = {"quantity": 3, "operation_id": str(uuid4())}
        for _ in range(2):
            result = self.client.post(url, body, format="json")
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(result.data["stock_quantity"], 8)
        result = self.client.post(url, {**body, "quantity": 4}, format="json")
        self.assertEqual(result.status_code, 400)
        self.assertEqual(InventoryMovement.objects.filter(product=self.product, movement_type="restock").count(), 1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(url, body, format="json").status_code, 404)

    def test_mobile_product_registration_and_opening_movement(self):
        url = reverse("product-list")
        data = {
            "shop": self.shop.pk, "name": "Tea", "price": "19.95",
            "barcode": "00100", "opening_quantity": 0,
        }
        created = self.client.post(url, data, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertNotIn("opening_quantity", created.data)
        product = Product.objects.get(pk=created.data["id"])
        self.assertEqual(product.stock_quantity, 0)
        self.assertEqual(product.inventory_movements.get().movement_type, "opening")
        self.assertEqual(self.client.post(url, data, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {**data, "shop": self.foreign.pk}, format="json").status_code, 400)
        bad = self.client.post(url, {**data, "barcode": "00200", "opening_quantity": -1}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertFalse(Product.objects.filter(shop=self.shop, barcode="00200").exists())

    def test_analytics_can_be_scoped_to_an_owned_shop(self):
        sale_url = reverse("sale-list")
        purchase = self.client.post(sale_url, {
            "shop": self.shop.id, "items": [{"product": self.product.id, "quantity": 1}],
        }, format="json")
        self.assertEqual(purchase.status_code, 201)
        second = Shop.objects.create(name="Another", owner=self.owner, address="Itahari")
        response = self.client.get(reverse("analytics-summary"), {"shop": self.shop.id})
        self.assertEqual(response.data["summary"]["total_revenue"], "1.25")
        for shop in (second, self.foreign):
            response = self.client.get(reverse("analytics-summary"), {"shop": shop.id})
            self.assertEqual(response.data["summary"]["total_transactions"], 0)
        stories = self.client.get(reverse("business-stories"), {"shop": second.id})
        self.assertEqual(stories.data["sales"]["code"], "no_sales")

    def count_payload(self, physical=3):
        url = reverse("stocktake-snapshot", args=[self.product.pk])
        count = self.client.get(url).data
        return {
            "request_id": str(uuid4()), "reason": "Shelf recount",
            "counts": [{"product": self.product.pk, "expected": count["stock_quantity"],
                        "revision": count["revision"], "physical": physical}],
        }

    def test_stocktake_confirms_signed_audit_and_is_idempotent(self):
        url = reverse("stocktake-list", args=[self.shop.pk])
        body = self.count_payload()
        self.assertEqual(self.product.inventory_movements.count(), 1)
        first = self.client.post(url, body, format="json")
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(first.data["counts"][0]["difference"], -2)
        replay = self.client.post(url, body, format="json")
        self.assertEqual(replay.status_code, 200, replay.data)
        self.assertEqual(replay.data, first.data)
        self.assertEqual(self.client.get(url).data["count"], 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 3)
        adjustment = self.product.inventory_movements.get(movement_type="adjustment")
        self.assertEqual(adjustment.stocktake.reason, "Shelf recount")
        self.assertEqual(adjustment.quantity_change, -2)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, body, format="json").status_code, 404)

    def test_stocktake_rejects_movement_even_if_quantity_returns_to_baseline(self):
        url = reverse("stocktake-list", args=[self.shop.pk])
        body = self.count_payload()
        self.client.post(reverse("inventory-restock", args=[self.product.pk]), {"quantity": 1}, format="json")
        response = self.client.post(reverse("sale-list"), {
            "shop": self.shop.id, "items": [{"product": self.product.id, "quantity": 1}],
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 5)
        result = self.client.post(url, body, format="json")
        self.assertEqual(result.status_code, 409, result.data)
        self.assertEqual(self.client.get(url).data["count"], 0)
        self.assertFalse(self.product.inventory_movements.filter(movement_type="adjustment").exists())

    def test_menu_category_and_filtered_lists_respect_shop_scope(self):
        another = Shop.objects.create(owner=self.owner, name="Second", address="City")
        Product.objects.create(shop=another, name="Other", price="1", menu_category="Drinks")
        url = reverse("product-detail", args=[self.product.pk])
        category = {"menu_category": "  Drinks  "}
        result = self.client.patch(url, category, format="json")
        self.assertEqual(result.data["menu_category"], "Drinks")
        self.assertEqual(self.client.patch(url, {"menu_category": "a" * 61}, format="json").status_code, 400)
        body = {"shop": self.shop.pk, "items": [{"product": self.product.pk, "quantity": 2}]}
        self.assertEqual(self.client.post(reverse("sale-list"), body, format="json").status_code, 201)
        for endpoint in ("product-list", "inventory-list", "saleitem-list"):
            response = self.client.get(reverse(endpoint), {"shop": self.shop.pk})
            self.assertEqual(len(response.data), 1)
            self.assertEqual(self.client.get(reverse(endpoint), {"shop": self.foreign.pk}).data, [])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.patch(url, category, format="json").status_code, 404)
        self.client.force_authenticate(self.owner)
        self.client.patch(url, {"menu_category": ""}, format="json")
        self.product.refresh_from_db()
        self.assertEqual(self.product.menu_category, "")
        self.assertEqual(self.product.stock_quantity, 3)
