"""Conservative OCR parsing for printed invoices. Results are review suggestions."""
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher
import re
import unicodedata

MAX_ROWS = 100
MAX_QUANTITY = 2147483647
MONEY = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?"
CURRENCY = r"(?:(?:NPR|Rs\.?)\s*)?"
ROW = re.compile(
    rf"^(?P<name>.+?)\s+(?P<quantity>{MONEY})\s+"
    rf"{CURRENCY}(?P<unit_cost>{MONEY})\s+{CURRENCY}(?P<line_total>{MONEY})$",
    re.IGNORECASE,
)
SUPPLIER = re.compile(r"^(?:supplier(?: name)?|vendor(?: name)?|आपूर्तिकर्ता)\s*[:：]\s*(.+)$", re.I)
NUMBER = re.compile(
    r"\b(?:invoice|bill)\s*(?:no\.?|number|#|ref\.?|id)\s*[:#]?\s*([A-Z0-9][A-Z0-9./_-]{0,79})",
    re.I,
)
NEPALI_NUMBER = re.compile(r"(?:बिल|बीजक)\s*(?:नं\.?|नम्बर|संख्या)\s*[:：#]?\s*([^\s:]{1,80})")
DATE = re.compile(r"(?:^|\s)(?:invoice date|date|मिति)\s*[:：]?\s*([0-9]{1,4}[-/.][0-9]{1,2}[-/.][0-9]{1,4})", re.I)
TOTAL = re.compile(
    rf"^(?:grand total|invoice total|amount due|total payable|total|कुल(?: जम्मा)?)\s*[:：]?\s*{CURRENCY}({MONEY})$",
    re.I,
)
ADJUSTMENT = re.compile(
    rf"^(?P<label>vat|tax|shipping|delivery|freight|discount)\s*[:：]?\s*(?:[+-]\s*)?{CURRENCY}(?P<value>{MONEY})$",
    re.I,
)
HEADER = re.compile(r"(?:product|description|item).*?(?:qty|quantity)", re.I)
NON_ITEM = re.compile(r"^(?:sub\s*total|invoice\b|tax\b|vat\b|balance\b|cash\b|paid\b|terms\b|"
                      r"grand total\b|total\b|discount\b|shipping\b|delivery\b|freight\b|thank\b)", re.I)


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def product_key(value):
    # Keep marks used in scripts such as Devanagari and normalize punctuation.
    return " ".join("".join(
        char if char.isalnum() or unicodedata.category(char).startswith("M") else " "
        for char in normalized(value)
    ).split())


def ascii_digits(value):
    return "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char
                   for char in unicodedata.normalize("NFKC", value))


def money(value):
    return format(Decimal(value.replace(",", "")), ".2f")


def invoice_date(value, today):
    parts = re.split(r"[-/.]", value)
    if len(parts[0]) == 4:
        year, month, day = map(int, parts)
        ambiguous = False
    elif len(parts[2]) == 4:
        day, month, year = map(int, parts)
        ambiguous = day <= 12 and month <= 12 and day != month
        if month > 12 and day <= 12:
            day, month = month, day
    else:
        return "", False
    if year > today.year + 1:
        return "", False
    try:
        return date(year, month, day).isoformat(), ambiguous
    except ValueError:
        return "", False


def parse_invoice(text, today):
    result = {
        "supplier": "", "number": "", "invoice_date": "", "total": "",
        "adjustment": "0.00", "adjustment_note": "", "lines": [], "warnings": [],
    }
    warnings = result["warnings"]
    lines = [line.strip() for line in ascii_digits(text).splitlines() if line.strip()]
    rejected = []
    adjustment = Decimal(0)
    labels = []
    in_table = False
    for line in lines:
        if len(line) > 350:
            continue
        if found := SUPPLIER.match(line):
            result["supplier"] = found[1][:160]
            continue
        has_metadata = False
        if found := NUMBER.search(line) or NEPALI_NUMBER.search(line):
            result["number"] = found[1].rstrip(".")
            has_metadata = True
        if found := DATE.search(line):
            result["invoice_date"], ambiguous = invoice_date(found[1], today)
            if ambiguous:
                warnings.append("Verify the date. An ambiguous numeric date was read day-first.")
            has_metadata = True
        if has_metadata:
            continue
        if found := TOTAL.match(line):
            result["total"] = money(found[1])
            in_table = False
            continue
        if found := ADJUSTMENT.match(line):
            label = found["label"].casefold()
            value = Decimal(found["value"].replace(",", ""))
            adjustment += -value if label == "discount" else value
            labels.append(label)
            continue
        if HEADER.search(line):
            in_table = True
            continue
        if NON_ITEM.match(line):
            continue
        if found := ROW.match(line):
            if not any(char.isalpha() for char in found["name"]):
                continue
            if len(result["lines"]) >= MAX_ROWS:
                warnings.append(f"Only the first {MAX_ROWS} recognized rows are included. Review the source text.")
                break
            count = Decimal(found["quantity"].replace(",", ""))
            quantity = int(count) if count == count.to_integral_value() and 0 < count <= MAX_QUANTITY else ""
            unit_cost, line_total = money(found["unit_cost"]), money(found["line_total"])
            result["lines"].append({
                "name": found["name"][:150], "quantity": quantity,
                "unit_cost": unit_cost, "line_total": line_total,
            })
        elif in_table and len(rejected) < 4:
            rejected.append(line[:120])

    if not result["supplier"]:
        candidate = next((line for line in lines[:5] if any(char.isalpha() for char in line)
                          and not NON_ITEM.match(line) and not DATE.search(line)
                          and len(line) <= 350 and not HEADER.search(line) and not ROW.match(line)
                          and normalized(line) not in {"tax invoice", "bill", "tax bill", "purchase invoice"}), "")
        if candidate:
            result["supplier"] = candidate[:160]
            warnings.append("The supplier name was inferred. Verify it against the invoice.")
    for key, label in [("supplier", "Supplier name"), ("number", "Invoice number"),
                       ("invoice_date", "Gregorian invoice date"), ("total", "Invoice total")]:
        if not result[key]:
            warnings.append(f"{label} could not be read. Enter it in the review.")
    if rejected:
        warnings.append("Some table rows were not parsed. Check the extracted text and add missing rows.")
    if not result["lines"]:
        warnings.append("No complete line items were recognized. Add rows from the invoice, or retake a clearer image.")
    if any(not row["quantity"] or row["quantity"] * Decimal(row["unit_cost"]) != Decimal(row["line_total"])
           for row in result["lines"]):
        warnings.append("Some quantities or line totals need correction.")
    result["adjustment"] = format(adjustment, ".2f")
    result["adjustment_note"] = ", ".join(labels)
    if result["total"] and result["lines"]:
        expected = sum(Decimal(row["line_total"]) for row in result["lines"]) + adjustment
        if expected != Decimal(result["total"]):
            warnings.append("Recognized line totals and adjustments do not add up to the invoice total.")
    return result


def match_products(lines, products):
    catalog = [(product["id"], product_key(product["name"])) for product in products]
    results = []
    for line in lines:
        key = product_key(line["name"])
        exact = [pk for pk, name in catalog if key and key == name]
        if len(exact) == 1:
            results.append({**line, "match": "matched", "product": exact[0], "candidates": exact})
            continue
        scores = sorted(
            ((SequenceMatcher(None, key, name).ratio(), pk) for pk, name in catalog if key and name),
            reverse=True,
        )
        candidates = exact[:5] or [pk for score, pk in scores if score >= 0.74][:3]
        results.append({
            **line, "match": "uncertain" if candidates else "unmatched",
            "product": None, "candidates": candidates,
        })
    return results
