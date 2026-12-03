import csv
import io
import re

from datetime import date, datetime, time, timezone as utc_timezone
from decimal import Decimal, InvalidOperation
from .inventory import deduct_stock

MAX_FILE_SIZE = 1024 * 1024
MAX_ROWS = 1000

REQUIRED_COLUMNS = {
    "sale_ref",
    "date",
    "product_id",
    "quantity",
    "unit_price",
}


class CSVImportError(Exception):
    pass


def parse_sales_csv(uploaded_file):

    raw = uploaded_file.read(MAX_FILE_SIZE + 1)

    if len(raw) > MAX_FILE_SIZE:
        raise CSVImportError("File exceeds 1 MB.")

    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CSVImportError("CSV must use UTF-8 encoding.")

    reader = csv.DictReader(
        io.StringIO(content),
        strict=True,
    )

    transactions = {}

    try:
        headers = reader.fieldnames or []

        if set(headers) != REQUIRED_COLUMNS or len(headers) != len(REQUIRED_COLUMNS):
            raise CSVImportError("Invalid CSV columns.")

        for count, row in enumerate(reader, start=1):

            line = reader.line_num

            if count > MAX_ROWS:
                raise CSVImportError("Maximum 1000 rows allowed.")

            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("Incorrect column count.")

                reference = row["sale_ref"].strip().upper()

                if not re.fullmatch(r"[A-Z0-9_-]{1,100}", reference):
                    raise ValueError("Invalid sale reference.")

                sold_date = date.fromisoformat(row["date"].strip())

                product_id = int(row["product_id"])
                quantity = int(row["quantity"])
                price = Decimal(row["unit_price"])

                if not 1 <= product_id <= 9223372036854775807:
                    raise ValueError("Invalid product ID.")

                if not 1 <= quantity <= 2147483647:
                    raise ValueError("Invalid quantity.")

                if (
                    not price.is_finite()
                    or price < 0
                    or price > Decimal("99999999.99")
                    or price.as_tuple().exponent < -2
                ):
                    raise ValueError("Invalid unit price.")

                sale = transactions.setdefault(
                    reference,
                    {
                        "date": sold_date,
                        "items": [],
                    },
                )

                if sale["date"] != sold_date:
                    raise ValueError("Inconsistent transaction date.")

                if len(sale["items"]) >= 100:
                    raise ValueError("Maximum 100 items per sale.")

                if any(item["product_id"] == product_id for item in sale["items"]):
                    raise ValueError("Duplicate product in transaction.")

                sale["items"].append(
                    {
                        "product_id": product_id,
                        "quantity": quantity,
                        "unit_price": price,
                    }
                )

            except (ValueError, InvalidOperation) as exc:
                raise CSVImportError(f"Line {line}: {exc}") from exc

    except csv.Error as exc:
        raise CSVImportError(f"Invalid CSV format: {exc}") from exc

    if not transactions:
        raise CSVImportError("CSV contains no transactions.")

    return transactions


from datetime import datetime, time
from django.core.exceptions import ValidationError
from django.db import transaction, IntegrityError
from django.utils import timezone

from .models import Shop, Product, Sale, SaleItem


def import_sales_csv(
    user,
    shop_id,
    uploaded_file,
    *,
    same_day_policy=None,
):

    if not user.is_authenticated:
        raise CSVImportError("Authentication required.")

    if not (user.is_superuser or user.groups.filter(name="Shop Owner").exists()):
        raise CSVImportError("Permission denied.")

        # Reject unsupported inventory policies before
    # processing or modifying any transaction data.
    if same_day_policy not in (None, "historical", "deduct"):
        raise CSVImportError("Invalid same-day inventory policy.")

    transactions = parse_sales_csv(uploaded_file)

    try:
        with transaction.atomic():

            shops = Shop.objects.select_for_update()

            if not user.is_superuser:
                shops = shops.filter(owner=user)

            shop = shops.filter(pk=shop_id).first()

            if shop is None:
                raise CSVImportError("Shop is unavailable.")

            duplicates = list(
                Sale.objects.filter(
                    shop=shop,
                    external_reference__in=transactions.keys(),
                ).values_list("external_reference", flat=True)
            )

            if duplicates:
                raise CSVImportError(
                    f"Existing sale references: {', '.join(duplicates)}"
                )

            product_ids = {
                item["product_id"]
                for sale in transactions.values()
                for item in sale["items"]
            }

            products = {
                product.pk: product
                for product in Product.objects.select_for_update()
                .filter(
                    shop=shop,
                    pk__in=product_ids,
                )
                .order_by("pk")
            }

            if set(products) != product_ids:
                raise CSVImportError("One or more products do not belong to this shop.")

            local_timezone = timezone.get_default_timezone()
            today = timezone.localdate(timezone=local_timezone)

            for reference, data in transactions.items():

                # Prevent future transactions from entering
                # historical sales and inventory records.
                if data["date"] > today:
                    raise CSVImportError(f"{reference}: Future dates are not allowed.")

                # Validate timezone conversion before creating
                # any transaction records.
                try:
                    local_dt = timezone.make_aware(
                        datetime.combine(data["date"], time.min),
                        local_timezone,
                    )

                    utc_dt = local_dt.astimezone(utc_timezone.utc)

                except (OverflowError, ValueError) as exc:
                    raise CSVImportError(
                        f"{reference}: Date is outside the supported range."
                    ) from exc

                # Protect MySQL from dates outside its supported
                # DATETIME storage range after UTC conversion.
                if utc_dt.year < 1000:
                    raise CSVImportError(
                        f"{reference}: Date is outside the supported database range."
                    )

            sale_count = 0
            item_count = 0
            total_revenue = Decimal("0.00")

            for reference, data in transactions.items():

                sold_at = timezone.make_aware(
                    datetime.combine(data["date"], time.min),
                    local_timezone,
                )

                sale = Sale.objects.create(
                    shop=shop,
                    sold_at=sold_at,
                    external_reference=reference,
                )

                sale_count += 1
                for item in data["items"]:

                    # Preserve the imported transaction
                    # and its original selling price.
                    sale_item = SaleItem.objects.create(
                        sale=sale,
                        product=products[item["product_id"]],
                        quantity=item["quantity"],
                        unit_price=item["unit_price"],
                    )

                    # Apply inventory rules atomically
                    # to prevent partial imports.
                    deduct_stock(
                        user,
                        sale_item.pk,
                        csv_import=True,
                        same_day_policy=same_day_policy,
                    )

                    # Count each imported item and its revenue only once
                    # to prevent misleading financial summaries.
                    item_count += 1
                    total_revenue += item["quantity"] * item["unit_price"]

            return {
                "sales_created": sale_count,
                "items_created": item_count,
                "total_revenue": str(total_revenue),
            }

    except ValidationError as exc:
        raise CSVImportError("; ".join(exc.messages)) from exc

    except IntegrityError as exc:
        raise CSVImportError(
            "Database constraint violation. Import cancelled."
        ) from exc
