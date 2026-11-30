from decimal import Decimal
from django.db.models import F, Sum, Count
from django.db.models.functions import TruncDate
from .models import SaleItem


def get_filtered_items(owner, start_date=None, end_date=None, product_id=None):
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

    return items


def get_sales_summary(owner):
    items = get_filtered_items(owner)

    return items.aggregate(
        total_revenue=Sum(
            F("quantity") * F("unit_price"),
            default=Decimal("0.00"),
        ),
        total_units=Sum("quantity", default=0),
        total_transactions=Count("sale_id", distinct=True),
    )


def get_product_ranking(owner):
    items = get_filtered_items(owner)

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


def get_daily_revenue(owner):
    items = get_filtered_items(owner)

    daily = (
        items.annotate(day=TruncDate("sale__sold_at"))
        .values("day")
        .annotate(total_revenue=Sum(F("quantity") * F("unit_price")))
        .order_by("day")
    )

    return list(daily)
