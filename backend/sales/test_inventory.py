from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import Shop, Product, Sale, SaleItem, InventoryMovement
from .inventory import (
    initialize_stock,
    restock_product,
    deduct_stock,
    MAX_STOCK_QUANTITY,
)

User = get_user_model()


class InventoryServiceTest(TestCase):

    # Create reusable test records so every test runs
    # independently without touching real business data.
    def setUp(self):

        self.owner = User.objects.create_user(username="inventory_owner")

        group, _ = Group.objects.get_or_create(name="Shop Owner")

        self.owner.groups.add(group)

        self.shop = Shop.objects.create(
            owner=self.owner,
            name="Ram Store",
            address="Itahari",
        )

        self.product = Product.objects.create(
            shop=self.shop,
            name="Rice",
            price=Decimal("100.00"),
        )

    # Always retrieve the latest stock from the database.
    def get_stock(self):
        self.product.refresh_from_db()
        return self.product.stock_quantity

    # Create a recorded sale item for testing deductions.
    def create_sale_item(self, quantity):

        sale = Sale.objects.create(shop=self.shop)

        return SaleItem.objects.create(
            sale=sale,
            product=self.product,
            quantity=quantity,
            unit_price=self.product.price,
        )

    # Unknown inventory must not be treated as empty stock.
    def test_initial_stock_is_unknown(self):
        self.assertIsNone(self.get_stock())

    # Verify that opening stock activates inventory tracking.
    def test_initialize_stock(self):

        initialize_stock(self.owner, self.product.pk, 100)

        self.assertEqual(self.get_stock(), 100)
        self.assertIsNotNone(self.product.stock_tracking_started_at)

    # Empty shelves must support inventory activation.
    def test_initialize_zero_stock(self):

        initialize_stock(self.owner, self.product.pk, 0)

        self.assertEqual(self.get_stock(), 0)

    # Prevent invalid opening balances.
    def test_negative_opening_stock_rejected(self):

        with self.assertRaises(ValidationError):
            initialize_stock(self.owner, self.product.pk, -10)

        self.assertIsNone(self.get_stock())

    # Prevent an established balance from being overwritten.
    def test_duplicate_initialization_rejected(self):

        initialize_stock(self.owner, self.product.pk, 100)

        with self.assertRaises(ValidationError):
            initialize_stock(self.owner, self.product.pk, 200)

        self.assertEqual(self.get_stock(), 100)

    # Require an opening balance before accepting restocks.
    def test_restock_before_initialization_rejected(self):

        with self.assertRaises(ValidationError):
            restock_product(self.owner, self.product.pk, 50)

    # Verify that incoming inventory increases stock.
    def test_valid_restock(self):

        initialize_stock(self.owner, self.product.pk, 100)
        restock_product(self.owner, self.product.pk, 50)

        self.assertEqual(self.get_stock(), 150)

    # Prevent invalid quantities from changing stock.
    def test_invalid_restock_quantities(self):

        initialize_stock(self.owner, self.product.pk, 100)

        for quantity in (0, -10, 2.5, 5.0, "50", True, None):

            with self.subTest(quantity=quantity):

                with self.assertRaises(ValidationError):
                    restock_product(
                        self.owner,
                        self.product.pk,
                        quantity,
                    )

        self.assertEqual(self.get_stock(), 100)

    # Prevent database integer overflow.
    def test_stock_overflow_rejected(self):

        initialize_stock(
            self.owner,
            self.product.pk,
            MAX_STOCK_QUANTITY,
        )

        with self.assertRaises(ValidationError):
            restock_product(self.owner, self.product.pk, 1)

        self.assertEqual(self.get_stock(), MAX_STOCK_QUANTITY)

    # Verify that a recorded sale decreases stock.
    def test_sale_deducts_stock(self):

        initialize_stock(self.owner, self.product.pk, 100)

        item = self.create_sale_item(20)

        deduct_stock(self.owner, item.pk)

        self.assertEqual(self.get_stock(), 80)

    # Prevent inventory balances from becoming negative.
    def test_insufficient_stock_rejected(self):

        initialize_stock(self.owner, self.product.pk, 10)

        item = self.create_sale_item(20)

        with self.assertRaises(ValidationError):
            deduct_stock(self.owner, item.pk)

        self.assertEqual(self.get_stock(), 10)

    # Prevent the same transaction from deducting twice.
    def test_duplicate_deduction_rejected(self):

        initialize_stock(self.owner, self.product.pk, 100)

        item = self.create_sale_item(20)

        deduct_stock(self.owner, item.pk)

        with self.assertRaises(ValidationError):
            deduct_stock(self.owner, item.pk)

        self.assertEqual(self.get_stock(), 80)

    # Preserve sales for products with unknown inventory.
    def test_unknown_stock_sale(self):

        item = self.create_sale_item(20)

        deduct_stock(self.owner, item.pk)

        self.assertIsNone(self.get_stock())

        self.assertFalse(
            InventoryMovement.objects.filter(product=self.product).exists()
        )

    # Ensure the audit trail explains the final balance.
    def test_inventory_movement_reconciliation(self):

        initialize_stock(self.owner, self.product.pk, 100)
        restock_product(self.owner, self.product.pk, 50)

        item = self.create_sale_item(20)

        deduct_stock(self.owner, item.pk)

        movements = InventoryMovement.objects.filter(product=self.product)

        self.assertEqual(movements.count(), 3)

        movement_total = sum(movements.values_list("quantity_change", flat=True))

        self.assertEqual(movement_total, 130)
        self.assertEqual(movement_total, self.get_stock())


from rest_framework.test import APITestCase


class InventorySalesIntegrationTest(APITestCase):

    # Prepare two tracked products so transactions
    # involving multiple products can be verified.
    def setUp(self):

        self.owner = User.objects.create_user(username="sales_inventory_owner")

        group, _ = Group.objects.get_or_create(name="Shop Owner")

        self.owner.groups.add(group)

        self.shop = Shop.objects.create(
            owner=self.owner,
            name="Ram Store",
            address="Itahari",
        )

        self.rice = Product.objects.create(
            shop=self.shop,
            name="Rice",
            price=Decimal("100.00"),
        )

        self.milk = Product.objects.create(
            shop=self.shop,
            name="Milk",
            price=Decimal("80.00"),
        )

        initialize_stock(self.owner, self.rice.pk, 100)
        initialize_stock(self.owner, self.milk.pk, 10)

        self.client.force_authenticate(user=self.owner)

    # Submit sales through the actual REST endpoint
    # instead of bypassing transaction validation.
    def create_sale(self, items):

        return self.client.post(
            "/api/sales/",
            {
                "shop": self.shop.pk,
                "items": items,
            },
            format="json",
        )

    # Verify that successful sales update inventory.
    def test_manual_sale_deducts_stock(self):

        response = self.create_sale(
            [
                {
                    "product": self.rice.pk,
                    "quantity": 20,
                }
            ]
        )

        self.assertEqual(response.status_code, 201)

        self.rice.refresh_from_db()

        self.assertEqual(self.rice.stock_quantity, 80)

    # Verify that one sale can deduct multiple products.
    def test_multiple_product_sale(self):

        response = self.create_sale(
            [
                {
                    "product": self.rice.pk,
                    "quantity": 20,
                },
                {
                    "product": self.milk.pk,
                    "quantity": 5,
                },
            ]
        )

        self.assertEqual(response.status_code, 201)

        self.rice.refresh_from_db()
        self.milk.refresh_from_db()

        self.assertEqual(self.rice.stock_quantity, 80)
        self.assertEqual(self.milk.stock_quantity, 5)

    # Prevent overselling from creating incomplete sales.
    def test_overselling_rejected(self):

        response = self.create_sale(
            [
                {
                    "product": self.rice.pk,
                    "quantity": 101,
                }
            ]
        )

        self.assertEqual(response.status_code, 400)

        self.rice.refresh_from_db()

        self.assertEqual(self.rice.stock_quantity, 100)
        self.assertEqual(Sale.objects.count(), 0)
        self.assertEqual(SaleItem.objects.count(), 0)

    # Roll back the entire transaction when a later
    # product fails, including earlier stock deductions.
    def test_multiple_product_sale_rollback(self):

        response = self.create_sale(
            [
                {
                    "product": self.rice.pk,
                    "quantity": 20,
                },
                {
                    "product": self.milk.pk,
                    "quantity": 11,
                },
            ]
        )

        self.assertEqual(response.status_code, 400)

        self.rice.refresh_from_db()
        self.milk.refresh_from_db()

        self.assertEqual(self.rice.stock_quantity, 100)
        self.assertEqual(self.milk.stock_quantity, 10)

        self.assertEqual(Sale.objects.count(), 0)
        self.assertEqual(SaleItem.objects.count(), 0)

        # Only the two original opening movements
        # should survive the failed transaction.
        self.assertEqual(InventoryMovement.objects.count(), 2)

    # Allow stock to reach exactly zero without
    # incorrectly rejecting a valid transaction.
    def test_sell_entire_available_stock(self):

        response = self.create_sale(
            [
                {
                    "product": self.milk.pk,
                    "quantity": 10,
                }
            ]
        )

        self.assertEqual(response.status_code, 201)

        self.milk.refresh_from_db()

        self.assertEqual(self.milk.stock_quantity, 0)

    # Preserve sales functionality for legacy products
    # whose physical stock has not been initialized.
    def test_untracked_product_sale(self):

        product = Product.objects.create(
            shop=self.shop,
            name="Noodles",
            price=Decimal("25.00"),
        )

        response = self.create_sale(
            [
                {
                    "product": product.pk,
                    "quantity": 5,
                }
            ]
        )

        self.assertEqual(response.status_code, 201)

        product.refresh_from_db()

        self.assertIsNone(product.stock_quantity)

        self.assertFalse(InventoryMovement.objects.filter(product=product).exists())


from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone


class InventoryCSVIntegrationTest(APITestCase):

    # Prepare tracked inventory and an authenticated
    # shopkeeper to test the complete CSV API workflow.
    def setUp(self):

        self.owner = User.objects.create_user(username="csv_inventory_owner")

        group, _ = Group.objects.get_or_create(name="Shop Owner")

        self.owner.groups.add(group)

        self.shop = Shop.objects.create(
            owner=self.owner,
            name="Ram Store",
            address="Itahari",
        )

        self.product = Product.objects.create(
            shop=self.shop,
            name="Rice",
            price=Decimal("100.00"),
        )

        product = initialize_stock(self.owner, self.product.pk, 100)

        self.today = timezone.localdate(product.stock_tracking_started_at)

        self.yesterday = self.today - timedelta(days=1)

        self.client.force_authenticate(user=self.owner)

    # Generate a fresh CSV file for each request
    # using the existing transaction import format.
    def import_csv(self, rows, policy=None):

        content = (
            "sale_ref,date,product_id,quantity,unit_price\n" + "\n".join(rows) + "\n"
        )

        uploaded_file = SimpleUploadedFile(
            "sales.csv",
            content.encode("utf-8"),
            content_type="text/csv",
        )

        payload = {
            "shop": self.shop.pk,
            "file": uploaded_file,
        }

        if policy is not None:
            payload["same_day_policy"] = policy

        return self.client.post(
            "/api/sales/import/",
            payload,
            format="multipart",
        )

    # Read the latest balance after each import.
    def get_stock(self):
        self.product.refresh_from_db()
        return self.product.stock_quantity

    # Historical sales must not reduce a physical
    # opening balance that already reflects them.
    def test_historical_csv_preserves_stock(self):

        response = self.import_csv(
            [f"HIST001,{self.yesterday}," f"{self.product.pk},20,100.00"]
        )

        self.assertIn(response.status_code, (200, 201))
        self.assertEqual(self.get_stock(), 100)
        self.assertEqual(Sale.objects.count(), 1)
        self.assertEqual(InventoryMovement.objects.count(), 1)

    # Same-day transactions require an explicit policy
    # because CSV dates do not include transaction times.
    def test_same_day_policy_required(self):

        response = self.import_csv(
            [f"SAME001,{self.today}," f"{self.product.pk},20,100.00"]
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.get_stock(), 100)
        self.assertEqual(Sale.objects.count(), 0)

    # Allow same-day transactions to be recorded
    # without changing the opening stock.
    def test_same_day_historical_policy(self):

        response = self.import_csv(
            [f"SAME002,{self.today}," f"{self.product.pk},20,100.00"],
            policy="historical",
        )

        self.assertIn(response.status_code, (200, 201))
        self.assertEqual(self.get_stock(), 100)
        self.assertEqual(Sale.objects.count(), 1)

    # Deduct stock when the shopkeeper confirms
    # that same-day sales occurred after opening.
    def test_same_day_deduct_policy(self):

        response = self.import_csv(
            [f"SAME003,{self.today}," f"{self.product.pk},30,100.00"], policy="deduct"
        )

        self.assertIn(response.status_code, (200, 201))
        self.assertEqual(self.get_stock(), 70)

        self.assertEqual(InventoryMovement.objects.count(), 2)

    # Prevent duplicate CSV imports from deducting
    # inventory more than once.
    def test_duplicate_import_preserves_stock(self):

        rows = [f"DUP001,{self.today}," f"{self.product.pk},20,100.00"]

        first = self.import_csv(rows, policy="deduct")
        second = self.import_csv(rows, policy="deduct")

        self.assertIn(first.status_code, (200, 201))
        self.assertEqual(second.status_code, 400)

        self.assertEqual(self.get_stock(), 80)
        self.assertEqual(Sale.objects.count(), 1)

    # Reject imports that would create negative stock.
    def test_csv_overselling_rejected(self):

        response = self.import_csv(
            [f"OVER001,{self.today}," f"{self.product.pk},101,100.00"], policy="deduct"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.get_stock(), 100)
        self.assertEqual(Sale.objects.count(), 0)
        self.assertEqual(SaleItem.objects.count(), 0)

    # Roll back every transaction in the file when
    # any later transaction fails inventory validation.
    def test_entire_csv_rollback(self):

        response = self.import_csv(
            [
                f"ROLL001,{self.today}," f"{self.product.pk},20,100.00",
                f"ROLL002,{self.today}," f"{self.product.pk},90,100.00",
            ],
            policy="deduct",
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(self.get_stock(), 100)
        self.assertEqual(Sale.objects.count(), 0)
        self.assertEqual(SaleItem.objects.count(), 0)

        self.assertEqual(InventoryMovement.objects.count(), 1)

    # Prevent unsupported inventory policy values.
    def test_invalid_policy_rejected(self):

        response = self.import_csv(
            [f"INVALID001,{self.today}," f"{self.product.pk},20,100.00"],
            policy="invalid",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.get_stock(), 100)
        self.assertEqual(Sale.objects.count(), 0)

    # Verify that untracked products can still
    # receive imported sales without invented stock.
    def test_untracked_product_csv(self):

        product = Product.objects.create(
            shop=self.shop,
            name="Noodles",
            price=Decimal("25.00"),
        )

        response = self.import_csv(
            [f"LEGACY001,{self.today}," f"{product.pk},20,25.00"]
        )

        self.assertIn(response.status_code, (200, 201))

        product.refresh_from_db()

        self.assertIsNone(product.stock_quantity)

        self.assertFalse(InventoryMovement.objects.filter(product=product).exists())

    # Transactions after inventory activation must
    # deduct stock without requiring a same-day policy.
    def test_csv_after_activation_date(self):

        self.product.refresh_from_db()

        self.product.stock_tracking_started_at -= timedelta(days=1)

        self.product.save(update_fields=["stock_tracking_started_at"])

        response = self.import_csv(
            [f"LATER001,{self.today}," f"{self.product.pk},20,100.00"]
        )

        self.assertIn(response.status_code, (200, 201))
        self.assertEqual(self.get_stock(), 80)
        # Reject extreme dates before timezone conversion

    # or database storage can cause an unexpected failure.
    def test_csv_extreme_dates_rejected(self):

        invalid_dates = [
            "0001-01-01",
            "0999-12-31",
            "1000-01-01",
            "9999-12-31",
        ]

        for index, invalid_date in enumerate(invalid_dates):

            with self.subTest(date=invalid_date):

                response = self.import_csv(
                    [f"EXTREME{index},{invalid_date}," f"{self.product.pk},2,100.00"]
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.get_stock(), 100)

                self.assertFalse(
                    Sale.objects.filter(
                        shop=self.shop,
                        external_reference=f"EXTREME{index}",
                    ).exists()
                )

    # Ensure the earliest safe Kathmandu midnight
    # remains compatible with UTC database storage.
    def test_csv_valid_database_boundary(self):

        response = self.import_csv(
            [f"BOUNDARY001,1000-01-02," f"{self.product.pk},2,100.00"]
        )

        self.assertIn(response.status_code, (200, 201))

        self.assertTrue(
            Sale.objects.filter(
                shop=self.shop,
                external_reference="BOUNDARY001",
            ).exists()
        )

        self.assertEqual(self.get_stock(), 100)

    # Prevent a mixed CSV batch from creating partial
    # sales or changing stock when one date is invalid.
    def test_csv_invalid_date_batch_rollback(self):

        response = self.import_csv(
            [
                f"VALID001,{self.yesterday}," f"{self.product.pk},2,100.00",
                f"INVALID001,0001-01-01," f"{self.product.pk},2,100.00",
            ]
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            Sale.objects.filter(
                shop=self.shop,
                external_reference__in=[
                    "VALID001",
                    "INVALID001",
                ],
            ).exists()
        )

        self.assertEqual(self.get_stock(), 100)
        # Protect opening stock when UTC and Kathmandu

    # have different calendar dates.
    def test_kathmandu_inventory_boundary(self):
        from datetime import datetime, timezone as utc

        Product.objects.filter(pk=self.product.pk).update(
            stock_tracking_started_at=datetime(
                2026,
                11,
                30,
                18,
                15,
                tzinfo=utc.utc,
            )
        )

        # November 30 is historical in Kathmandu.
        response = self.import_csv([f"TZ001,2026-11-30,{self.product.pk},5,100.00"])

        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.get_stock(), 100)

        # December 1 is the local activation date.
        response = self.import_csv(
            [f"TZ002,2026-12-01,{self.product.pk},5,100.00"], policy="deduct"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.get_stock(), 95)

        # Ensure each imported item contributes to revenue

    # exactly once without losing decimal precision.
    def test_csv_response_monetary_precision(self):
        response = self.import_csv(
            [
                f"MONEY001,{self.yesterday},{self.product.pk},3,10.15",
                f"MONEY002,{self.yesterday},{self.product.pk},2,20.25",
            ]
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["sales_created"], 2)
        self.assertEqual(response.data["items_created"], 2)
        self.assertEqual(response.data["total_revenue"], "70.95")
        self.assertEqual(self.get_stock(), 100)


class InventoryAPITest(APITestCase):

    # Prepare separate shop owners to verify that
    # inventory data cannot leak across businesses.
    def setUp(self):

        group, _ = Group.objects.get_or_create(name="Shop Owner")

        self.owner = User.objects.create_user(username="inventory_api_owner")

        self.outsider = User.objects.create_user(username="inventory_api_outsider")

        self.normal_user = User.objects.create_user(username="inventory_api_normal")

        self.admin_user = User.objects.create_superuser(
            username="inventory_api_admin",
            password=None,
        )

        self.owner.groups.add(group)
        self.outsider.groups.add(group)

        self.shop = Shop.objects.create(
            owner=self.owner,
            name="Ram Store",
            address="Itahari",
        )

        self.other_shop = Shop.objects.create(
            owner=self.outsider,
            name="Shyam Store",
            address="Itahari",
        )

        self.product = Product.objects.create(
            shop=self.shop,
            name="Rice",
            price=Decimal("100.00"),
        )

        self.other_product = Product.objects.create(
            shop=self.other_shop,
            name="Milk",
            price=Decimal("80.00"),
        )

        self.base = f"/api/inventory/{self.product.pk}/"

        self.client.force_authenticate(user=self.owner)

    # Retrieve the latest balance after API operations.
    def get_stock(self):
        self.product.refresh_from_db()
        return self.product.stock_quantity

    # Submit stock operations through the real API.
    def stock_request(self, action, quantity):

        return self.client.post(
            self.base + action + "/",
            {"quantity": quantity},
            format="json",
        )

    # Prevent unauthenticated inventory access.
    def test_anonymous_access_rejected(self):

        self.client.force_authenticate(user=None)

        response = self.client.get("/api/inventory/")

        self.assertEqual(response.status_code, 403)

    # Require the Shop Owner role or administrator access.
    def test_unauthorized_role_rejected(self):

        self.client.force_authenticate(user=self.normal_user)

        response = self.client.get("/api/inventory/")

        self.assertEqual(response.status_code, 403)

    # Ensure inventory lists contain only owned products.
    def test_inventory_list_ownership(self):

        response = self.client.get("/api/inventory/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        self.assertEqual(
            response.data[0]["id"],
            self.product.pk,
        )

    # Prevent another owner from viewing inventory.
    def test_cross_owner_detail_rejected(self):

        self.client.force_authenticate(user=self.outsider)

        response = self.client.get(self.base)

        self.assertEqual(response.status_code, 404)

    # Prevent another owner from activating inventory.
    def test_cross_owner_initialize_rejected(self):

        self.client.force_authenticate(user=self.outsider)

        response = self.stock_request("initialize", 100)

        self.assertEqual(response.status_code, 404)
        self.assertIsNone(self.get_stock())

    # Prevent another owner from modifying stock.
    def test_cross_owner_restock_rejected(self):

        initialize_stock(self.owner, self.product.pk, 100)

        self.client.force_authenticate(user=self.outsider)

        response = self.stock_request("restock", 50)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.get_stock(), 100)

    # Protect private inventory movement history.
    def test_cross_owner_movements_rejected(self):

        self.client.force_authenticate(user=self.outsider)

        response = self.client.get(self.base + "movements/")

        self.assertEqual(response.status_code, 404)

    # Preserve legitimate administrator access.
    def test_admin_access(self):

        self.client.force_authenticate(user=self.admin_user)

        response = self.client.get(self.base)

        self.assertEqual(response.status_code, 200)

    # Verify opening stock through the API.
    def test_initialize_inventory(self):

        response = self.stock_request("initialize", 100)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.get_stock(), 100)

    # Verify restocking through the API.
    def test_restock_inventory(self):

        initialize_stock(self.owner, self.product.pk, 100)

        response = self.stock_request("restock", 50)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.get_stock(), 150)

    # Reject quantities that are not valid integers.
    def test_invalid_quantity_types(self):

        initialize_stock(self.owner, self.product.pk, 100)

        invalid_values = (
            -10,
            0,
            2.5,
            5.0,
            "50",
            True,
            False,
            None,
            MAX_STOCK_QUANTITY + 1,
        )

        for quantity in invalid_values:

            with self.subTest(quantity=quantity):

                response = self.stock_request("restock", quantity)

                self.assertEqual(response.status_code, 400)

        self.assertEqual(self.get_stock(), 100)

    # Prevent direct inventory balance modification.
    def test_direct_inventory_patch_rejected(self):

        initialize_stock(self.owner, self.product.pk, 100)

        response = self.client.patch(
            self.base,
            {"stock_quantity": 9999},
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(self.get_stock(), 100)

    # Ensure ordinary product updates cannot bypass
    # the inventory management engine.
    def test_product_patch_preserves_stock(self):

        initialize_stock(self.owner, self.product.pk, 100)

        response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {
                "price": "120.00",
                "stock_quantity": 9999,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.get_stock(), 100)

        self.assertEqual(
            self.product.price,
            Decimal("120.00"),
        )

    # Simulate an outdated product instance to verify
    # that saving product details cannot restore old stock.
    def test_stale_product_update_preserves_stock(self):

        from .serializers import ProductSerializer

        initialize_stock(self.owner, self.product.pk, 100)

        stale_product = Product.objects.get(pk=self.product.pk)

        restock_product(self.owner, self.product.pk, 50)

        serializer = ProductSerializer(
            instance=stale_product,
            data={"price": "120.00"},
            partial=True,
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        serializer.save()

        self.assertEqual(self.get_stock(), 150)

        self.assertEqual(
            self.product.price,
            Decimal("120.00"),
        )

    # Ensure movement history is accessible but
    # cannot be modified through the REST API.
    def test_movement_history_read_only(self):

        initialize_stock(self.owner, self.product.pk, 100)

        restock_product(self.owner, self.product.pk, 50)

        url = self.base + "movements/"

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

        response = self.client.post(
            url,
            {"quantity_change": 999},
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(self.get_stock(), 150)


from django.contrib import admin
from django.test import RequestFactory
from django.urls import reverse


class InventoryAdminProtectionTest(TestCase):

    # Prepare real inventory records and an administrator
    # to verify protection against accidental data changes.
    def setUp(self):

        self.admin_user = User.objects.create_superuser(
            username="inventory_admin",
            password=None,
        )

        self.owner = User.objects.create_user(username="protected_shop_owner")

        group, _ = Group.objects.get_or_create(name="Shop Owner")

        self.owner.groups.add(group)

        self.shop = Shop.objects.create(
            owner=self.owner,
            name="Ram Store",
            address="Itahari",
        )

        self.product = Product.objects.create(
            shop=self.shop,
            name="Rice",
            price=Decimal("100.00"),
        )

        initialize_stock(self.owner, self.product.pk, 100)

        self.request = RequestFactory().get("/admin/")
        self.request.user = self.admin_user

        self.client.force_login(self.admin_user)

    # Prevent shop deletion from destroying
    # associated business records.
    def test_shop_deletion_blocked(self):

        model_admin = admin.site._registry[Shop]

        self.assertFalse(model_admin.has_delete_permission(self.request, self.shop))

    # Prevent product deletion from damaging
    # sales and inventory history.
    def test_product_deletion_blocked(self):

        model_admin = admin.site._registry[Product]

        self.assertFalse(model_admin.has_delete_permission(self.request, self.product))

    # Prevent administrators from bypassing
    # inventory initialization and restocking services.
    def test_inventory_fields_read_only(self):

        model_admin = admin.site._registry[Product]

        fields = model_admin.get_readonly_fields(self.request, self.product)

        self.assertIn("stock_quantity", fields)
        self.assertIn("stock_tracking_started_at", fields)

    # Prevent products from being transferred
    # to another shop through the admin interface.
    def test_product_shop_read_only(self):

        model_admin = admin.site._registry[Product]

        fields = model_admin.get_readonly_fields(self.request, self.product)

        self.assertIn("shop", fields)

    # Preserve ownership of existing shops.
    def test_shop_owner_read_only(self):

        model_admin = admin.site._registry[Shop]

        fields = model_admin.get_readonly_fields(self.request, self.shop)

        self.assertIn("owner", fields)

    # Protect recorded transactions and audit history
    # against unauthorized administrative changes.
    def test_transaction_models_read_only(self):

        for model in (Sale, SaleItem, InventoryMovement):

            with self.subTest(model=model.__name__):

                model_admin = admin.site._registry[model]

                self.assertFalse(model_admin.has_add_permission(self.request))

                self.assertFalse(model_admin.has_change_permission(self.request))

                self.assertFalse(model_admin.has_delete_permission(self.request))

    # Prevent deleting a user whose shops contain
    # important business and inventory records.
    def test_shop_owner_deletion_blocked(self):

        model_admin = admin.site._registry[User]

        self.assertFalse(model_admin.has_delete_permission(self.request, self.owner))

    # Prevent bulk user deletion from bypassing
    # individual shop owner protection.
    def test_bulk_user_deletion_blocked(self):

        model_admin = admin.site._registry[User]

        self.assertFalse(model_admin.has_delete_permission(self.request))

    # Verify that a direct admin deletion request
    # cannot remove an existing product.
    def test_direct_product_deletion_blocked(self):

        response = self.client.post(
            reverse(
                "admin:sales_product_delete",
                args=[self.product.pk],
            ),
            {"post": "yes"},
        )

        self.assertEqual(response.status_code, 403)

        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    # Verify that an outdated admin product object
    # cannot overwrite a newer inventory balance.
    def test_admin_update_preserves_stock(self):

        stale_product = Product.objects.get(pk=self.product.pk)

        restock_product(self.owner, self.product.pk, 50)

        stale_product.price = Decimal("120.00")

        model_admin = admin.site._registry[Product]

        model_admin.save_model(
            self.request,
            stale_product,
            form=None,
            change=True,
        )

        self.product.refresh_from_db()

        self.assertEqual(self.product.stock_quantity, 150)

        self.assertEqual(
            self.product.price,
            Decimal("120.00"),
        )
