from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Shop, Product, Sale, SaleItem
from .analytics import (
    get_sales_summary,
    get_product_performance,
    get_period_sales,
    get_period_comparison,
)

from django.contrib.auth.models import Group
from rest_framework.test import APITestCase
from rest_framework import status


class SalesAnalyticsTest(TestCase):

    # Create reusable test data so every test runs
    # independently without affecting real shop records.
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="analytics_owner")

        self.shop = Shop.objects.create(
            owner=self.owner,
            name="Test Shop",
            address="Itahari",
        )

        self.rice = Product.objects.create(
            shop=self.shop,
            name="Rice",
            price=Decimal("150.00"),
        )

        self.milk = Product.objects.create(
            shop=self.shop,
            name="Milk",
            price=Decimal("50.00"),
        )

        self.kathmandu = ZoneInfo("Asia/Kathmandu")

        # Create historical transactions with known revenue
        # so we can verify calculations against exact values.
        self.create_sale(1, self.rice, 2, "100.00")
        self.create_sale(8, self.rice, 3, "100.00")
        self.create_sale(9, self.milk, 4, "50.00")

    # Reuse transaction creation logic to avoid repeating
    # the same database operations in every test.
    def create_sale(self, day, product, quantity, price):
        sale = Sale.objects.create(
            shop=self.shop,
            sold_at=datetime(
                2026,
                11,
                day,
                12,
                0,
                tzinfo=self.kathmandu,
            ),
        )

        SaleItem.objects.create(
            sale=sale,
            product=product,
            quantity=quantity,
            unit_price=Decimal(price),
        )

        return sale

    # Ensure revenue uses historical transaction prices
    # instead of the current product catalogue price.
    def test_sales_summary(self):
        result = get_sales_summary(self.owner)

        self.assertEqual(result["total_revenue"], Decimal("700.00"))
        self.assertEqual(result["total_units"], 9)
        self.assertEqual(result["total_transactions"], 3)

    # Ensure product rankings correctly identify
    # the strongest and weakest selling products.
    def test_product_performance(self):
        result = get_product_performance(self.owner)

        self.assertEqual(
            result["highest_by_revenue"]["product_id"],
            self.rice.id,
        )

        self.assertEqual(
            result["lowest_by_revenue"]["product_id"],
            self.milk.id,
        )

        self.assertEqual(
            result["highest_by_quantity"]["product_id"],
            self.rice.id,
        )

        self.assertEqual(
            result["lowest_by_quantity"]["product_id"],
            self.milk.id,
        )

    # Ensure transactions are grouped correctly
    # when the dashboard displays different time periods.
    def test_period_sales(self):
        daily = get_period_sales(self.owner, "daily")
        weekly = get_period_sales(self.owner, "weekly")
        monthly = get_period_sales(self.owner, "monthly")

        self.assertEqual(len(daily), 3)
        self.assertEqual(len(weekly), 3)
        self.assertEqual(len(monthly), 1)

        self.assertEqual(
            monthly[0]["total_revenue"],
            Decimal("700.00"),
        )

    # Verify that equal-length periods produce
    # the correct revenue difference and growth percentage.
    def test_period_comparison(self):
        result = get_period_comparison(
            self.owner,
            start_date=date(2026, 11, 8),
            end_date=date(2026, 11, 14),
        )

        self.assertEqual(
            result["current_period"]["total_revenue"],
            Decimal("500.00"),
        )

        self.assertEqual(
            result["previous_period"]["total_revenue"],
            Decimal("200.00"),
        )

        self.assertEqual(
            result["revenue_difference"],
            Decimal("300.00"),
        )

        self.assertEqual(
            result["growth_percentage"],
            Decimal("150.00"),
        )

        self.assertEqual(result["trend"], "increasing")

    # Prevent division-by-zero errors when a shop
    # has no revenue in the previous period.
    def test_zero_previous_revenue(self):
        result = get_period_comparison(
            self.owner,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 7),
        )

        self.assertIsNone(result["growth_percentage"])
        self.assertEqual(result["trend"], "increasing")

    # Prevent financial information from leaking
    # between different shop owners.
    def test_ownership_isolation(self):
        another_owner = get_user_model().objects.create_user(username="another_owner")

        result = get_sales_summary(another_owner)

        self.assertEqual(result["total_revenue"], Decimal("0.00"))
        self.assertEqual(result["total_transactions"], 0)

    # Create sales one second apart across Nepal's midnight.
    def create_boundary_sales(self, year, month, day):
        from datetime import timedelta

        before = datetime(
            year,
            month,
            day,
            23,
            59,
            59,
            tzinfo=self.kathmandu,
        )

        for sold_at, quantity in [
            (before, 1),
            (before + timedelta(seconds=1), 2),
        ]:
            sale = Sale.objects.create(
                shop=self.shop,
                sold_at=sold_at,
            )

            SaleItem.objects.create(
                sale=sale,
                product=self.rice,
                quantity=quantity,
                unit_price=Decimal("100.00"),
            )

    # Keep transactions on their correct Kathmandu dates.
    def test_kathmandu_midnight(self):
        self.create_boundary_sales(2026, 12, 3)

        rows = get_period_sales(
            self.owner,
            "daily",
            start_date=date(2026, 12, 3),
            end_date=date(2026, 12, 4),
        )

        self.assertEqual(
            [(r["period"], r["total_revenue"]) for r in rows],
            [
                (date(2026, 12, 3), Decimal("100.00")),
                (date(2026, 12, 4), Decimal("200.00")),
            ],
        )

    # Separate Sunday sales from the following week.
    def test_kathmandu_weekly_boundary(self):
        self.create_boundary_sales(2026, 12, 6)

        rows = get_period_sales(
            self.owner,
            "weekly",
            start_date=date(2026, 12, 6),
            end_date=date(2026, 12, 7),
        )

        self.assertEqual(
            [(r["period"], r["total_revenue"]) for r in rows],
            [
                (date(2026, 11, 30), Decimal("100.00")),
                (date(2026, 12, 7), Decimal("200.00")),
            ],
        )

    # Prevent revenue from entering the wrong month.
    def test_kathmandu_monthly_boundary(self):
        self.create_boundary_sales(2026, 12, 31)

        rows = get_period_sales(
            self.owner,
            "monthly",
            start_date=date(2026, 12, 31),
            end_date=date(2027, 1, 1),
        )

        self.assertEqual(
            [(r["period"], r["total_revenue"]) for r in rows],
            [
                (date(2026, 12, 1), Decimal("100.00")),
                (date(2027, 1, 1), Decimal("200.00")),
            ],
        )

    # Ensure daily revenue and date filters agree
    # when transactions cross Kathmandu midnight.
    def test_kathmandu_daily_revenue_filter(self):
        from .analytics import get_daily_revenue

        self.create_boundary_sales(2026, 12, 3)

        for day, expected in [(3, "100.00"), (4, "200.00")]:
            with self.subTest(day=day):
                target = date(2026, 12, day)

                rows = get_daily_revenue(
                    self.owner,
                    start_date=target,
                    end_date=target,
                )

                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["day"], target)
                self.assertEqual(
                    rows[0]["total_revenue"],
                    Decimal(expected),
                )

        # Protect API date filtering from UTC midnight errors.

    def test_kathmandu_sales_api_filter(self):
        from rest_framework.test import APIClient

        group, _ = Group.objects.get_or_create(name="Shop Owner")
        self.owner.groups.add(group)

        self.create_boundary_sales(2026, 12, 3)

        client = APIClient()
        client.force_authenticate(user=self.owner)

        for day in [3, 4]:
            with self.subTest(day=day):
                target = f"2026-12-{day:02d}"

                response = client.get(
                    "/api/sales/",
                    {
                        "start_date": target,
                        "end_date": target,
                    },
                )

                self.assertEqual(response.status_code, 200)

                rows = response.data

                if isinstance(rows, dict):
                    rows = rows["results"]

                self.assertEqual(len(rows), 1)
                self.assertEqual(
                    rows[0]["sold_at"][:10],
                    target,
                )

        # Protect monetary values from floating-point

    # rounding during JSON rendering.
    def test_monetary_json_precision(self):
        import json
        from rest_framework.renderers import JSONRenderer
        from .views import preserve_decimal_precision

        data = {
            "summary": {
                "total_revenue": Decimal("9999999999999999.99"),
                "total_units": 5,
            },
            "daily_revenue": [{"total_revenue": Decimal("70.95")}],
            "comparison": None,
        }

        rendered = JSONRenderer().render(preserve_decimal_precision(data))

        result = json.loads(rendered)

        self.assertEqual(
            result["summary"]["total_revenue"],
            "9999999999999999.99",
        )
        self.assertEqual(
            result["daily_revenue"][0]["total_revenue"],
            "70.95",
        )
        self.assertEqual(result["summary"]["total_units"], 5)
        self.assertIsNone(result["comparison"])


# Verify that the analytics API protects financial data
# and returns accurate results to authorized users.


class AnalyticsAPITest(APITestCase):

    endpoint = "/api/analytics/summary/"

    # Create two independent businesses to detect
    # accidental exposure of another owner's sales.
    def setUp(self):
        User = get_user_model()

        self.owner1 = User.objects.create_user(username="api_owner1")

        self.owner2 = User.objects.create_user(username="api_owner2")

        self.normal_user = User.objects.create_user(username="normal_user")

        group, _ = Group.objects.get_or_create(name="Shop Owner")

        self.owner1.groups.add(group)
        self.owner2.groups.add(group)

        self.shop1 = Shop.objects.create(
            owner=self.owner1,
            name="Ram Store",
            address="Itahari",
        )

        self.shop2 = Shop.objects.create(
            owner=self.owner2,
            name="Shyam Store",
            address="Itahari",
        )

        self.product1 = Product.objects.create(
            shop=self.shop1,
            name="Rice",
            price=Decimal("100.00"),
        )

        self.product2 = Product.objects.create(
            shop=self.shop2,
            name="Milk",
            price=Decimal("80.00"),
        )

        # Use fixed dates so test results remain
        # consistent regardless of when tests run.
        sold_at = datetime(
            2026,
            11,
            8,
            12,
            0,
            tzinfo=ZoneInfo("Asia/Kathmandu"),
        )

        sale1 = Sale.objects.create(
            shop=self.shop1,
            sold_at=sold_at,
        )

        sale2 = Sale.objects.create(
            shop=self.shop2,
            sold_at=sold_at,
        )

        SaleItem.objects.create(
            sale=sale1,
            product=self.product1,
            quantity=2,
            unit_price=Decimal("100.00"),
        )

        SaleItem.objects.create(
            sale=sale2,
            product=self.product2,
            quantity=3,
            unit_price=Decimal("80.00"),
        )

    # Prevent anonymous visitors from accessing
    # private business analytics.
    def test_unauthenticated_access(self):
        response = self.client.get(self.endpoint)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # Authentication alone must not grant access
    # without the required business role.
    def test_unauthorized_role(self):
        self.client.force_authenticate(user=self.normal_user)

        response = self.client.get(self.endpoint)

        self.assertEqual(response.status_code, 403)

    # Ensure each owner receives only their own revenue.
    def test_owner_isolation(self):
        for owner, expected in [
            (self.owner1, "200.00"),
            (self.owner2, "240.00"),
        ]:
            with self.subTest(owner=owner.username):
                self.client.force_authenticate(user=owner)

                response = self.client.get(self.endpoint)

                self.assertEqual(response.status_code, 200)

                revenue = response.data["summary"]["total_revenue"]

                self.assertEqual(
                    Decimal(str(revenue)),
                    Decimal(expected),
                )

    # Prevent owners from retrieving another business's
    # financial records through product filters.
    def test_foreign_product_filter(self):
        self.client.force_authenticate(user=self.owner1)

        response = self.client.get(
            self.endpoint,
            {"product_id": self.product2.id},
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["summary"]["total_transactions"],
            0,
        )

        self.assertEqual(
            response.data["product_ranking"],
            [],
        )

    # Ensure invalid date ranges are rejected before
    # reaching the analytics calculation engine.
    def test_invalid_date_range(self):
        self.client.force_authenticate(user=self.owner1)

        response = self.client.get(
            self.endpoint,
            {
                "start_date": "2026-11-14",
                "end_date": "2026-11-08",
            },
        )

        self.assertEqual(response.status_code, 400)

    # Verify that the API exposes period comparisons
    # using the dates requested by the dashboard.
    def test_comparison_response(self):
        self.client.force_authenticate(user=self.owner1)

        response = self.client.get(
            self.endpoint,
            {
                "start_date": "2026-11-08",
                "end_date": "2026-11-14",
            },
        )

        self.assertEqual(response.status_code, 200)

        comparison = response.data["comparison"]

        self.assertEqual(comparison["trend"], "increasing")

        self.assertEqual(
            Decimal(str(comparison["revenue_difference"])),
            Decimal("200.00"),
        )

        self.assertIsNone(comparison["growth_percentage"])

    # Keep unrestricted analytics available even when
    # the dashboard does not request a comparison.
    def test_comparison_without_dates(self):
        self.client.force_authenticate(user=self.owner1)

        response = self.client.get(self.endpoint)

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["comparison"])

    # Reject extreme dates before unsafe calculations occur.
    def test_extreme_date_range_rejected(self):
        self.client.force_authenticate(user=self.owner1)

        cases = [
            ("0001-01-01", "0001-01-07"),
            ("0001-01-05", "0001-01-14"),
        ]

        for start_date, end_date in cases:
            with self.subTest(start_date=start_date):
                response = self.client.get(
                    self.endpoint,
                    {
                        "start_date": start_date,
                        "end_date": end_date,
                    },
                )

                self.assertEqual(response.status_code, 400)

    # Verify the actual HTTP response preserves monetary
    # precision without converting transaction counts.
    def test_api_monetary_json_precision(self):
        self.client.force_authenticate(user=self.owner1)

        response = self.client.get(self.endpoint)

        self.assertEqual(response.status_code, 200)

        result = response.json()
        summary = result["summary"]

        self.assertEqual(summary["total_revenue"], "200.00")
        self.assertEqual(summary["total_units"], 2)
        self.assertEqual(summary["total_transactions"], 1)

        for section in [
            "product_ranking",
            "daily_revenue",
            "daily_sales",
            "weekly_sales",
            "monthly_sales",
        ]:
            self.assertTrue(result[section])

            for row in result[section]:
                self.assertIsInstance(row["total_revenue"], str)
