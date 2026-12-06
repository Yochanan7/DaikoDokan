import { describe, expect, it } from "vitest";
import { money, saleItems, saleTotal, stockState, timestamp, withFilters, wholeQuantity } from "./business";

describe("sales and inventory contracts", () => {
  const products = [{ id: 7, price: "5.25" }];

  it("builds an integer-only sale payload from the current shop's products", () => {
    expect(saleItems([{ product: "7", quantity: "2" }], products)).toEqual([{ product: 7, quantity: 2 }]);
    for (const quantity of ["0", "-1", "2.5", "2e1", "2147483648", ""]) {
      expect(() => saleItems([{ product: "7", quantity }], products)).toThrow();
    }
    expect(() => saleItems([{ product: "8", quantity: "1" }], products)).toThrow();
    expect(() => saleItems([{ product: "7", quantity: "1" }, { product: "7", quantity: "2" }], products)).toThrow("once");
    expect(wholeQuantity("0", 0)).toBe(0);
  });

  it("keeps exact paisa when displaying a sale total", () => {
    expect(saleTotal([{ unit_price: "90.10", quantity: 3 }, { unit_price: "0.09", quantity: 7 }])).toBe("270.93");
    expect(money("9007199254740993.01")).toMatch(/9,007,199,254,740,993\.01/);
  });

  it("distinguishes untracked, out-of-stock, low-stock, and healthy products", () => {
    expect([null, 0, 5, 6].map((stock_quantity) => stockState({ stock_quantity }).text))
      .toEqual(["Not tracked", "Out of stock", "Low stock", "In stock"]);
  });

  it("passes only selected dates and renders timestamps in Kathmandu", () => {
    expect(withFilters("sales/", { shop: 1, start_date: "", end_date: "2026-12-07" }))
      .toBe("sales/?shop=1&end_date=2026-12-07");
    expect(timestamp("2026-12-06T18:30:00Z")).toMatch(/(?:Dec 7|7 Dec)/);
  });
});
