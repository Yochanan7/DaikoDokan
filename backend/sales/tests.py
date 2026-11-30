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

        group, _ = Group.objects.get_or_create(
            name="Shop Owner"
        )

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

        group, _ = Group.objects.get_or_create(
            name="Shop Owner"
        )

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
