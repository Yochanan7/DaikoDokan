from decimal import Decimal
from django.db.models import F, Sum, Count
from django.db.models.functions import TruncDate
from .models import SaleItem
from datetime import timedelta


def get_filtered_items(owner, start_date=None, end_date=None, product_id=None, shop=None):
    items = SaleItem.objects.filter(
        product__shop_id=F("sale__shop_id"),
    )

    if not owner.is_superuser:
        items = items.filter(
            sale__shop__owner=owner,
            product__shop__owner=owner,
        )

    if start_date:
        items = items.filter(sale__sold_at__date__gte=start_date)

    if end_date:
        items = items.filter(sale__sold_at__date__lte=end_date)

    if product_id is not None:
        items = items.filter(product_id=product_id)

    if shop is not None:
        items = items.filter(sale__shop_id=shop)

    return items


def get_sales_summary(owner, **filters):
    items = get_filtered_items(owner, **filters)

    return items.aggregate(
        total_revenue=Sum(
            F("quantity") * F("unit_price"),
            default=Decimal("0.00"),
        ),
        total_units=Sum("quantity", default=0),
        total_transactions=Count("sale_id", distinct=True),
    )


def get_product_ranking(owner, **filters):
    items = get_filtered_items(owner, **filters)

    ranking = (
        items.values(
            "product_id",
            "product__name",
        )
        .annotate(
            total_revenue=Sum(F("quantity") * F("unit_price")),
            total_units=Sum("quantity"),
        )
        .order_by("-total_revenue", "product_id")
    )

    return list(ranking)


def get_daily_revenue(owner, **filters):
    items = get_filtered_items(owner, **filters)

    daily = (
        items.annotate(day=TruncDate("sale__sold_at"))
        .values("day")
        .annotate(total_revenue=Sum(F("quantity") * F("unit_price")))
        .order_by("day")
    )

    return list(daily)


def get_product_performance(owner, **filters):
    ranking = get_product_ranking(owner, **filters)

    if not ranking:
        return {
            "highest_by_revenue": None,
            "lowest_by_revenue": None,
            "highest_by_quantity": None,
            "lowest_by_quantity": None,
        }

    return {
        "highest_by_revenue": max(
            ranking,
            key=lambda p: (p["total_revenue"], -p["product_id"]),
        ),
        "lowest_by_revenue": min(
            ranking,
            key=lambda p: (p["total_revenue"], p["product_id"]),
        ),
        "highest_by_quantity": max(
            ranking,
            key=lambda p: (p["total_units"], -p["product_id"]),
        ),
        "lowest_by_quantity": min(
            ranking,
            key=lambda p: (p["total_units"], p["product_id"]),
        ),
    }


def get_period_sales(owner, period="daily", **filters):
    from zoneinfo import ZoneInfo
    from django.db.models.functions import (
        TruncDate,
        TruncWeek,
        TruncMonth,
    )

    kathmandu = ZoneInfo("Asia/Kathmandu")

    truncators = {
        "daily": TruncDate,
        "weekly": TruncWeek,
        "monthly": TruncMonth,
    }

    if period not in truncators:
        raise ValueError("Invalid analytics period.")

    items = get_filtered_items(owner, **filters)

    rows = (
        items.annotate(
            period=truncators[period](
                "sale__sold_at",
                tzinfo=kathmandu,
            )
        )
        .values("period")
        .annotate(
            total_revenue=Sum(F("quantity") * F("unit_price")),
            total_units=Sum("quantity"),
            total_transactions=Count("sale_id", distinct=True),
        )
        .order_by("period")
    )

    result = []

    for row in rows:
        value = row["period"]

        if hasattr(value, "date"):
            value = value.date()

        row["period"] = value
        result.append(row)

    return result


# Compare equal-length periods so that shop owners
# can understand whether their business is improving.
def get_period_comparison(owner, start_date, end_date, **filters):

    # Prevent invalid date ranges from producing
    # misleading business comparisons.
    if start_date > end_date:
        raise ValueError("Invalid date range.")

    duration = (end_date - start_date).days + 1

    # Prevent extreme date ranges from producing a previous
    # period outside Python's supported calendar boundaries.
    # Raise a controlled error instead of allowing date
    # arithmetic to fail unexpectedly.
    try:
        previous_end = start_date - timedelta(days=1)
        previous_start = start_date - timedelta(days=duration)

    except OverflowError as exc:
        raise ValueError(
            "The selected date range cannot produce a valid previous period."
        ) from exc

    # Reuse existing analytics to preserve ownership
    # protection and historical transaction pricing.
    current = get_sales_summary(
        owner,
        start_date=start_date,
        end_date=end_date,
        **filters,
    )

    previous = get_sales_summary(
        owner,
        start_date=previous_start,
        end_date=previous_end,
        **filters,
    )

    # Calculate the financial difference between
    # the current and previous periods.
    current_revenue = current["total_revenue"]
    previous_revenue = previous["total_revenue"]

    difference = current_revenue - previous_revenue

    # Avoid division by zero when the previous
    # period has no revenue.
    growth_percentage = None

    if previous_revenue != 0:
        growth_percentage = (difference / previous_revenue * Decimal("100")).quantize(
            Decimal("0.01")
        )

    # Convert numerical differences into meaningful
    # business trends for the future storytelling engine.
    if difference > 0:
        trend = "increasing"
    elif difference < 0:
        trend = "decreasing"
    else:
        trend = "stable"

    # Return structured analytics that can be consumed
    # by the dashboard and data storytelling engine.
    return {
        "current_period": {
            "start_date": start_date,
            "end_date": end_date,
            **current,
        },
        "previous_period": {
            "start_date": previous_start,
            "end_date": previous_end,
            **previous,
        },
        "revenue_difference": difference,
        "growth_percentage": growth_percentage,
        "trend": trend,
    }
