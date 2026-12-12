import { describe, expect, it } from "vitest";
import { beginOperation, finishOperation, operationRejected } from "./operations";
import { checkoutAttempt, finishCheckout, receiptDate, receiptSummary, sameCheckout, sharedReceiptLink } from "./receipts";

function memoryStorage() {
  const entries = new Map();
  return {
    getItem: (key) => entries.get(key) ?? null,
    setItem: (key, value) => entries.set(key, value),
    removeItem: (key) => entries.delete(key),
  };
}

describe("receipts and checkout", () => {
  it("keeps the public receipt token in the fragment and requires HTTPS for network hosts", () => {
    expect(sharedReceiptLink("https://shop.example", "secret")).toBe("https://shop.example/receipt#secret");
    expect(sharedReceiptLink("http://127.0.0.1:5173", "secret")).toBe("http://127.0.0.1:5173/receipt#secret");
    expect(() => sharedReceiptLink("http://shop.example", "secret")).toThrow(/HTTPS/);
  });

  it("formats a transaction after midnight in Kathmandu even when it is the previous day in UTC", () => {
    expect(receiptDate("2026-12-09T18:30:00Z")).toBe("10 Dec 2026, 00:15");
  });

  it("reuses the same key on retry and reload, then allows a new identical sale after success", () => {
    const storage = memoryStorage();
    const rice = { product: 1, quantity: 2 };
    const milk = { product: 2, quantity: 3 };
    const first = checkoutAttempt(10, [rice, milk], null, storage);
    expect(first.id).toMatch(/^[a-f0-9-]{36}$/);
    const reordered = checkoutAttempt(10, [milk, rice], null, storage);
    expect(reordered.id).toBe(first.id);
    expect(checkoutAttempt(11, [rice, milk], null, storage).id).not.toBe(first.id);
    finishCheckout(10, first.id, storage);
    expect(checkoutAttempt(10, [rice, milk], null, storage).id).not.toBe(first.id);
  });

  it("uses a distinct confirmation for changed items and leaves it intact if an earlier confirmation completes", () => {
    const storage = memoryStorage();
    const first = checkoutAttempt(10, [{ product: 1, quantity: 1 }], null, storage);
    const changedCart = [{ product: 1, quantity: 2 }];
    expect(sameCheckout(first, changedCart)).toBe(false);
    const next = checkoutAttempt(10, changedCart, first, storage);
    expect(next.id).not.toBe(first.id);
    finishCheckout(10, first.id, storage);
    expect(checkoutAttempt(10, changedCart, null, storage).id).toBe(next.id);
  });
});

it("keeps large totals exact and rounds half a paisa up for the average", () => {
  expect(receiptSummary([])).toEqual({ total: "0.00", average: "0.00" });
  expect(receiptSummary([{ total: "1000000000000000.00" }, { total: "0.01" }]))
    .toEqual({ total: "1000000000000000.01", average: "500000000000000.01" });
});

it("keeps the operation ID if a retry loses its session or encounters a gateway error", () => {
  for (const status of [401, 403, 408, 429, 502]) {
    expect(operationRejected({ status, data: { detail: "Unavailable" } })).toBe(false);
  }
  expect(operationRejected({ status: 400, data: null })).toBe(false);
  expect(operationRejected({ status: 409, data: { code: "price_changed" } })).toBe(true);
});

it("reuses a restock ID after a lost response and rotates only on a new attempt", () => {
  const storage = memoryStorage();
  const key = "daiko-restock:4:17";
  const attempt = beginOperation(key, "3", null, storage);
  expect(beginOperation(key, "3", null, storage).id).toBe(attempt.id);
  expect(beginOperation("daiko-restock:4:18", "3", null, storage).id).not.toBe(attempt.id);
  finishOperation(key, attempt.id, storage);
  expect(beginOperation(key, "3", null, storage).id).not.toBe(attempt.id);
});
