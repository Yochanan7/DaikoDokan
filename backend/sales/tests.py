from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APITestCase
from rest_framework import status
from .models import Shop, Product, Sale, SaleItem

User = get_user_model()


class ProductAPITest(APITestCase):

    def setUp(self):
        self.owner1 = User.objects.create_user(
            username="owner1", password="testpass123"
        )

        self.owner2 = User.objects.create_user(
            username="owner2", password="testpass123"
        )

        group, _ = Group.objects.get_or_create(name="Shop Owner")

        self.owner1.groups.add(group)
        self.owner2.groups.add(group)

        self.shop1 = Shop.objects.create(
            owner=self.owner1, name="Ram Store", address="Itahari"
        )

        self.shop2 = Shop.objects.create(
            owner=self.owner2, name="Shyam Store", address="Itahari"
        )

        Product.objects.create(shop=self.shop1, name="Rice", price=100)

        Product.objects.create(shop=self.shop2, name="Milk", price=80)

    def test_unauthenticated_access(self):
        response = self.client.get("/api/products/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_owner1_products(self):
        self.client.force_authenticate(user=self.owner1)

        response = self.client.get("/api/products/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Rice")

    def test_owner2_products(self):
        self.client.force_authenticate(user=self.owner2)

        response = self.client.get("/api/products/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Milk")


class OwnershipAPITest(APITestCase):

    def setUp(self):
        self.owner1 = User.objects.create_user(
            username="owner1", password="testpass123"
        )
        self.owner2 = User.objects.create_user(
            username="owner2", password="testpass123"
        )

        group, _ = Group.objects.get_or_create(name="Shop Owner")

        self.owner1.groups.add(group)
        self.owner2.groups.add(group)

        self.shop1 = Shop.objects.create(
            owner=self.owner1, name="Ram Store", address="Itahari"
        )
        self.shop2 = Shop.objects.create(
            owner=self.owner2, name="Shyam Store", address="Itahari"
        )

        self.product1 = Product.objects.create(shop=self.shop1, name="Rice", price=100)
        self.product2 = Product.objects.create(shop=self.shop2, name="Milk", price=80)

        self.sale1 = Sale.objects.create(shop=self.shop1)
        self.sale2 = Sale.objects.create(shop=self.shop2)

        self.item1 = SaleItem.objects.create(
            sale=self.sale1, product=self.product1, quantity=2, unit_price=100
        )
        self.item2 = SaleItem.objects.create(
            sale=self.sale2, product=self.product2, quantity=3, unit_price=80
        )

    def test_unauthenticated_endpoints(self):
        for endpoint in ["shops", "sales", "sale-items"]:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(f"/api/{endpoint}/")
                self.assertEqual(response.status_code, 403)

    def test_owner1_data(self):
        self.client.force_authenticate(user=self.owner1)

        endpoints = {
            "shops": self.shop1.id,
            "sales": self.sale1.id,
            "sale-items": self.item1.id,
        }

        for endpoint, expected_id in endpoints.items():
            with self.subTest(endpoint=endpoint):
                response = self.client.get(f"/api/{endpoint}/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.data), 1)
                self.assertEqual(response.data[0]["id"], expected_id)

    def test_owner2_data(self):
        self.client.force_authenticate(user=self.owner2)

        endpoints = {
            "shops": self.shop2.id,
            "sales": self.sale2.id,
            "sale-items": self.item2.id,
        }

        for endpoint, expected_id in endpoints.items():
            with self.subTest(endpoint=endpoint):
                response = self.client.get(f"/api/{endpoint}/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.data), 1)
                self.assertEqual(response.data[0]["id"], expected_id)

    # Prevent owners from accessing another owner's records.
    def test_cross_owner_detail_access(self):
        self.client.force_authenticate(user=self.owner1)

        endpoints = [
            f"/api/shops/{self.shop2.pk}/",
            f"/api/sales/{self.sale2.pk}/",
            f"/api/sale-items/{self.item2.pk}/",
        ]

        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(endpoint)
                self.assertEqual(response.status_code, 404)

    # Prevent unauthorized modification of another shop.
    def test_cross_owner_shop_update(self):
        self.client.force_authenticate(user=self.owner1)

        original_name = self.shop2.name

        response = self.client.patch(
            f"/api/shops/{self.shop2.pk}/",
            {"name": "Unauthorized change"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)

        self.shop2.refresh_from_db()
        self.assertEqual(self.shop2.name, original_name)

    # Prevent unauthorized product modifications.
    def test_cross_owner_product_update(self):
        self.client.force_authenticate(user=self.owner1)

        product = self.item2.product
        original_price = product.price

        response = self.client.patch(
            f"/api/products/{product.pk}/",
            {"price": "1.00"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)

        product.refresh_from_db()
        self.assertEqual(product.price, original_price)

    # Prevent sales from being recorded against foreign shops.
    def test_cross_owner_sale_creation(self):
        self.client.force_authenticate(user=self.owner1)

        response = self.client.post(
            "/api/sales/",
            {
                "shop": self.shop2.pk,
                "items": [
                    {
                        "product": self.item2.product_id,
                        "quantity": 1,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("shop", response.data)

    # Prevent CSV imports into another owner's shop.
    def test_cross_owner_csv_import(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.utils import timezone

        self.client.force_authenticate(user=self.owner1)

        csv_content = (
            "sale_ref,date,product_id,quantity,unit_price\n"
            f"SEC001,{timezone.localdate()},"
            f"{self.item2.product_id},1,100.00\n"
        )

        uploaded_file = SimpleUploadedFile(
            "sales.csv",
            csv_content.encode("utf-8"),
            content_type="text/csv",
        )

        response = self.client.post(
            "/api/sales/import/",
            {
                "shop": self.shop2.pk,
                "file": uploaded_file,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["error"],
            "Shop is unavailable.",
        )

        # Confirm the rejected import created no transaction.
        from .models import Sale

        self.assertFalse(
            Sale.objects.filter(
                shop=self.shop2,
                external_reference="SEC001",
            ).exists()
        )

from django.test import SimpleTestCase
from .serializers import SaleItemInputSerializer


class SaleQuantityValidationTest(SimpleTestCase):

    # Ensure valid integer quantities remain supported.
    def test_valid_quantity(self):
        serializer = SaleItemInputSerializer(data={"product": 1, "quantity": 5})

        self.assertTrue(serializer.is_valid())

    # Prevent unintended quantity conversion and invalid values.
    def test_invalid_quantities(self):
        for quantity in [
            "5",
            5.0,
            2.5,
            True,
            False,
            0,
            -1,
            None,
            2147483648,
        ]:
            with self.subTest(quantity=quantity):
                serializer = SaleItemInputSerializer(
                    data={"product": 1, "quantity": quantity}
                )

                self.assertFalse(serializer.is_valid())
                self.assertIn("quantity", serializer.errors)
