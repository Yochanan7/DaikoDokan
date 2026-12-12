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

function checkoutStorageKey(shop) {
  return `daiko-checkout:${shop}`;
}

export function checkoutAttempt(shop, items, previous, storage) {
  const signature = JSON.stringify(items.map(({ product, quantity }) => [product, quantity]).sort((a, b) => a[0] - b[0]));
  if (!previous) {
    try {
      previous = JSON.parse((storage ?? window.sessionStorage).getItem(checkoutStorageKey(shop)));
    } catch {
      // The confirmation can still be retried within the mounted form.
    }
  }
  if (previous?.signature === signature && typeof previous.id === "string") return previous;

  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  const attempt = { signature, id: `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}` };
  try {
    (storage ?? window.sessionStorage).setItem(checkoutStorageKey(shop), JSON.stringify(attempt));
  } catch {
    // Storage may be disabled in the browser.
  }
  return attempt;
}

export function finishCheckout(shop, id, storage) {
  try {
    storage ??= window.sessionStorage;
    const key = checkoutStorageKey(shop);
    if (JSON.parse(storage.getItem(key))?.id === id) storage.removeItem(key);
  } catch {
    // Storage may be disabled in the browser.
  }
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
