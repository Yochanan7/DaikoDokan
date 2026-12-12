import { describe, expect, it } from "vitest";
import { parseAmount, parseQuantity, prepareInvoice } from "./invoices";

const catalog = [{ id: 1, stock_quantity: 5, revision: "922337203685477580" }];
const line = { name: "Milk", match: "matched", product: "1", quantity: "2", unit_cost: "0.10", line_total: "0.20" };

describe("supplier invoice review", () => {
  it("keeps cents exact and rejects invalid quantities and amounts", () => {
    expect(parseAmount("0.10") + parseAmount("0.20")).toBe(30n);
    expect(parseAmount("-1.10", true)).toBe(-110n);
    expect(parseAmount("-0.10")).toBeNull();
    expect(parseAmount("0.105")).toBeNull();
    expect(parseQuantity("2.5")).toBeNull();
    expect(parseQuantity("2147483648")).toBeNull();
  });

  it("previews cumulative stock and keeps purchase costs and revisions in the reviewed payload", () => {
    const rows = prepareInvoice([line, line], catalog);
    expect(rows.map(({ newStock }) => newStock)).toEqual([9, 9]);
    expect(rows[0].payload).toMatchObject({
      expected_stock: 5, revision: "922337203685477580", unit_cost: "0.10",
    });
    expect(rows[0].payload).not.toHaveProperty("price");
  });

  it("requires explicit catalog matching, stock tracking and corrected line totals", () => {
    const [unmatched, uncertain, invalid] = prepareInvoice([
      { ...line, product: "", match: "unmatched" },
      { ...line, product: "", match: "uncertain" },
      { ...line, line_total: "0.19" },
    ], catalog);
    expect(unmatched.error).toContain("Unmatched");
    expect(uncertain.error).toContain("Uncertain");
    expect(invalid.payload).toBeNull();
    expect(prepareInvoice([line], [{ ...catalog[0], stock_quantity: null }])[0].error).toContain("Initialize stock");
  });
});
