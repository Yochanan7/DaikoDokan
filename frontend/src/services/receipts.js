import { beginOperation, finishOperation } from "./operations";
import { fromPaisa, toPaisa } from "./business";

export function receiptSummary(rows) {
  const total = rows.reduce((sum, row) => sum + toPaisa(row.total), 0n);
  const count = BigInt(rows.length);
  const average = count ? (total + count / 2n) / count : 0n;
  return { total: fromPaisa(total), average: fromPaisa(average) };
}

const receiptTime = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "short", hourCycle: "h23", timeZone: "Asia/Kathmandu",
});

export const receiptDate = (value) => receiptTime.format(new Date(value));

function cartSignature(items) {
  return JSON.stringify(items.map(({ product, quantity }) => [product, quantity]).sort((a, b) => a[0] - b[0]));
}

export function sameCheckout(previous, items) {
  return previous.signature === cartSignature(items);
}

export function checkoutAttempt(shop, items, previous, storage) {
  return beginOperation(`daiko-checkout:${shop}`, cartSignature(items), previous, storage);
}

export function finishCheckout(shop, id, storage) {
  finishOperation(`daiko-checkout:${shop}`, id, storage);
}

export function receiptFilters(form) {
  const values = Object.fromEntries(new FormData(form));
  return {
    period: values.period,
    number: values.number.trim(),
    start_date: values.period === "custom" ? values.start_date : "",
    end_date: values.period === "custom" ? values.end_date : "",
    start_time: values.start_time,
    end_time: values.end_time,
  };
}

export function sharedReceiptLink(origin, token) {
  const url = new URL("/receipt", origin);
  if (url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname))) {
    throw new Error("Use trusted HTTPS to share receipts with customers.");
  }
  url.hash = token;
  return url.href;
}
