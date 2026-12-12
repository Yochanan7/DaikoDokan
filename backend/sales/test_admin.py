from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .inventory import initialize_stock
from .models import InventoryMovement, Product, Sale, SaleItem, Shop


class SalesAdminTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(username="admin")
        cls.owner = User.objects.create_user(username="owner")
        cls.staff = User.objects.create_user(username="staff", is_staff=True)
        cls.shop = Shop.objects.create(owner=cls.owner, name="Shop", address="Kathmandu")
        cls.other_shop = Shop.objects.create(owner=cls.staff, name="Other", address="Patan")
        cls.product = Product.objects.create(shop=cls.shop, name="Rice", price="100.00")
        initialize_stock(cls.admin, cls.product.pk, 8)
        cls.product.refresh_from_db()
        cls.movement = InventoryMovement.objects.get(product=cls.product)
        cls.sale = Sale.objects.create(shop=cls.shop)
        cls.item = SaleItem.objects.create(
            sale=cls.sale, product=cls.product, quantity=1, unit_price="100.00"
        )

    def test_shop_owner_and_unprivileged_staff_cannot_access_business_admin(self):
        url = reverse("admin:sales_shop_changelist")
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_admin_can_manage_catalog_without_reassigning_ownership_or_stock(self):
        self.client.force_login(self.admin)
        initial_tracking = self.product.stock_tracking_started_at
        for model, data in (
            ("shop", {"name": "New Shop", "address": "Kathmandu", "owner": self.owner.pk}),
            ("product", {"name": "Tea", "shop": self.shop.pk, "price": "42.00", "stock_quantity": 10}),
        ):
            url = reverse(f"admin:sales_{model}_add")
            with self.subTest(model=model):
                self.assertRedirects(self.client.post(url, data), reverse(f"admin:sales_{model}_changelist"))
        self.assertIsNone(Product.objects.get(name="Tea").stock_quantity)

        shop_url = reverse("admin:sales_shop_change", args=[self.shop.pk])
        product_url = reverse("admin:sales_product_change", args=[self.product.pk])
        self.assertRedirects(self.client.post(shop_url, {
            "name": "Updated Shop", "address": "Patan", "owner": self.staff.pk,
        }), reverse("admin:sales_shop_changelist"))
        self.assertRedirects(self.client.post(product_url, {
            "name": "Updated Rice", "price": "101.00", "shop": self.other_shop.pk,
            "barcode": "000013", "menu_category": "Meals",
            "stock_quantity": 100, "stock_tracking_started_at": "",
        }), reverse("admin:sales_product_changelist"))

        self.shop.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.shop.name, "Updated Shop")
        self.assertEqual(self.shop.owner_id, self.owner.pk)
        self.assertEqual(self.product.name, "Updated Rice")
        self.assertEqual(self.product.barcode, "000013")
        self.assertEqual(self.product.menu_category, "Meals")
        self.assertEqual(str(self.product.price), "101.00")
        self.assertEqual(self.product.shop_id, self.shop.pk)
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertEqual(self.product.stock_tracking_started_at, initial_tracking)
        self.assertEqual(self.product.inventory_movements.count(), 1)

    def test_transaction_and_inventory_records_are_read_only(self):
        self.client.force_login(self.admin)
        for model, obj in (
            ("sale", self.sale), ("saleitem", self.item),
            ("inventorymovement", self.movement),
        ):
            with self.subTest(model=model):
                self.assertEqual(self.client.get(reverse(f"admin:sales_{model}_changelist")).status_code, 200)
                detail = reverse(f"admin:sales_{model}_change", args=[obj.pk])
                self.assertEqual(self.client.get(detail).status_code, 200)
                self.assertEqual(self.client.post(detail).status_code, 403)
                self.assertEqual(self.client.post(reverse(f"admin:sales_{model}_add")).status_code, 403)

    def test_admin_cannot_delete_business_records(self):
        self.client.force_login(self.admin)
        for model, obj in (
            ("shop", self.shop), ("product", self.product), ("sale", self.sale),
            ("saleitem", self.item), ("inventorymovement", self.movement),
        ):
            with self.subTest(model=model):
                delete_url = reverse(f"admin:sales_{model}_delete", args=[obj.pk])
                self.assertEqual(self.client.post(delete_url, {"post": "yes"}).status_code, 403)
                self.client.post(reverse(f"admin:sales_{model}_changelist"), {
                    "action": "delete_selected", "_selected_action": [obj.pk], "post": "yes",
                })
                self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())
