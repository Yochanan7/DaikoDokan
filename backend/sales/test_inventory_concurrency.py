from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connections
from django.test import TransactionTestCase, skipUnlessDBFeature

from rest_framework.test import APIClient

from .models import (
    Shop,
    Product,
    Sale,
    SaleItem,
    InventoryMovement,
)

from .inventory import initialize_stock

User = get_user_model()


# Use real committed transactions so independent
# database connections can compete for the same stock.
@skipUnlessDBFeature("has_select_for_update")
class InventoryConcurrencyTest(TransactionTestCase):

    def setUp(self):

        self.owner = User.objects.create_user(
            username="concurrent_owner"
        )

        group, _ = Group.objects.get_or_create(
            name="Shop Owner"
        )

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

        initialize_stock(
            self.owner, self.product.pk, 10
        )

    # Give each worker its own database connection
    # and API client to simulate independent cashiers.
    def submit_sale(self, barrier, quantity, checkout_id):

        try:
            owner = User.objects.get(pk=self.owner.pk)

            client = APIClient()
            client.force_authenticate(user=owner)

            # Synchronize workers so both attempt
            # their transactions at approximately
            # the same time.
            barrier.wait(timeout=10)

            response = client.post(
                "/api/sales/",
                {
                    "shop": self.shop.pk,
                    **({"checkout_id": checkout_id} if checkout_id else {}),
                    "items": [
                        {
                            "product": self.product.pk,
                            "quantity": quantity,
                        }
                    ],
                },
                format="json",
            )

            return response.status_code

        finally:
            # Release thread-specific database
            # connections after each request.
            connections.close_all()

    # Execute two competing requests independently.
    def run_concurrent_sales(self, quantity, checkout_id=None):

        barrier = Barrier(2)

        with ThreadPoolExecutor(max_workers=2) as executor:

            first = executor.submit(
                self.submit_sale,
                barrier,
                quantity,
                checkout_id,
            )

            second = executor.submit(
                self.submit_sale,
                barrier,
                quantity,
                checkout_id,
            )

            return [
                first.result(timeout=30),
                second.result(timeout=30),
            ]

    # Prevent two simultaneous sales from consuming
    # more stock than the shop physically possesses.
    def test_concurrent_overselling_prevented(self):

        results = self.run_concurrent_sales(8)

        self.assertCountEqual(results, [201, 400])

        self.product.refresh_from_db()

        self.assertEqual(
            self.product.stock_quantity, 2
        )

        self.assertEqual(Sale.objects.count(), 1)
        self.assertEqual(SaleItem.objects.count(), 1)

        self.assertEqual(
            InventoryMovement.objects.count(), 2
        )

        movement_total = sum(
            InventoryMovement.objects.values_list(
                "quantity_change", flat=True
            )
        )

        self.assertEqual(movement_total, 2)

    # Allow both simultaneous transactions when
    # sufficient stock exists for both customers.
    def test_concurrent_valid_sales(self):

        results = self.run_concurrent_sales(4)

        self.assertCountEqual(results, [201, 201])

        self.product.refresh_from_db()

        self.assertEqual(
            self.product.stock_quantity, 2
        )

        self.assertEqual(Sale.objects.count(), 2)
        self.assertEqual(SaleItem.objects.count(), 2)

        self.assertEqual(
            InventoryMovement.objects.count(), 3
        )

        movement_total = sum(
            InventoryMovement.objects.values_list(
                "quantity_change", flat=True
            )
        )

        self.assertEqual(movement_total, 2)

    def test_two_confirmations_of_one_checkout_deduct_only_once(self):
        results = self.run_concurrent_sales(8, str(uuid4()))
        self.assertEqual(results, [201, 201])
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)
        self.assertEqual(Sale.objects.count(), 1)
        self.assertEqual(SaleItem.objects.count(), 1)
        self.assertEqual(InventoryMovement.objects.filter(movement_type="sale").count(), 1)
