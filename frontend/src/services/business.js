import { apiRequest } from "./api";

export const read = (url, signal) => apiRequest(url, { signal });
export const write = (url, json, method = "POST") => apiRequest(url, { method, json });

export function withFilters(path, filters) {
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  return query.size ? `${path}?${query}` : path;
}

const currency = new Intl.NumberFormat("en-NP", { style: "currency", currency: "NPR", currencyDisplay: "code" });
const integer = new Intl.NumberFormat("en-NP");
const dateFormat = new Intl.DateTimeFormat("en-NP", { dateStyle: "medium", timeZone: "Asia/Kathmandu" });
const timeFormat = new Intl.DateTimeFormat("en-NP", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kathmandu",
});

export const money = (value) => currency.format(value);
export const quantity = (value) => integer.format(value);
export const unitsLabel = (value) => `${quantity(value)} ${value === 1 ? "unit" : "units"}`;
export const dateLabel = (value) => dateFormat.format(new Date(value));
export const timestamp = (value) => timeFormat.format(new Date(value));

export const MAX_QUANTITY = 2147483647;
export const LOW_STOCK = 5;

export function wholeQuantity(value, minimum = 1) {
  if (!/^\d+$/.test(String(value))) return null;
  const number = Number(value);
  return Number.isInteger(number) && number >= minimum && number <= MAX_QUANTITY ? number : null;
}

export function stockState(product) {
  const stock = product.stock_quantity;
  if (stock === null) return { text: "Not tracked", tone: "neutral" };
  if (stock === 0) return { text: "Out of stock", tone: "danger" };
  if (stock <= LOW_STOCK) return { text: "Low stock", tone: "warning" };
  return { text: "In stock", tone: "success" };
}

export function saleItems(lines, products) {
  if (!lines.length || lines.length > 100) throw new Error("A sale requires 1 to 100 products.");
  const seen = new Set();

  return lines.map((line) => {
    const product = products.find(({ id }) => String(id) === line.product);
    const count = wholeQuantity(line.quantity);
    if (!product || count === null) throw new Error("Choose a product and enter a positive whole quantity for each line.");
    if (seen.has(product.id)) throw new Error("Enter each product once and combine its quantity.");
    seen.add(product.id);
    return { product: product.id, quantity: count };
  });
}

export function toPaisa(value) {
  const [rupees, paisa = ""] = value.split(".");
  return BigInt(rupees) * 100n + BigInt(paisa.padEnd(2, "0"));
}

export function fromPaisa(value) {
  return `${value / 100n}.${String(value % 100n).padStart(2, "0")}`;
}

export function saleTotal(items, priceField = "unit_price") {
  // Multiply integer paisa to keep displayed totals exact at any supported quantity.
  return fromPaisa(items.reduce((sum, item) =>
    sum + toPaisa(item[priceField]) * BigInt(item.quantity), 0n));
}

// A barcode scan changes the draft only. Django still confirms the sale.
export function addScannedProduct(lines, product, newId) {
  const id = String(product.id);
  const matching = lines.filter((line) => line.product === id);
  if (matching.length > 1) throw new Error("Combine duplicate product rows before scanning again.");
  if (matching.length === 1) {
    const count = wholeQuantity(matching[0].quantity);
    if (count === null || count >= MAX_QUANTITY) throw new Error("Check the existing product quantity.");
    return lines.map((line) => line.id === matching[0].id ? { ...line, quantity: String(count + 1) } : line);
  }
  const empty = lines.find((line) => !line.product);
  if (empty) return lines.map((line) => line.id === empty.id ? { ...line, product: id, quantity: "1" } : line);
  if (lines.length >= 100) throw new Error("A sale can contain at most 100 products.");
  return [...lines, { id: newId, product: id, quantity: "1" }];
}
