import { describe, expect, it } from "vitest";
import { addScannedProduct, MAX_QUANTITY } from "./business";

const product = { id: 7, barcode: "001234" };
const blank = { id: 0, product: "", quantity: "1" };

describe("barcode sale draft", () => {
  it("fills an empty row without adding a duplicate", () => {
    expect(addScannedProduct([blank], product, 1)).toEqual([{ id: 0, product: "7", quantity: "1" }]);
  });
  it("increments a repeated scan", () => {
    const first = addScannedProduct([blank], product, 1);
    expect(addScannedProduct(first, product, 2)[0].quantity).toBe("2");
    expect(first[0].quantity).toBe("1");
  });
  it("appends a different product", () => {
    const first = addScannedProduct([blank], product, 1);
    expect(addScannedProduct(first, { id: 8 }, 2)).toHaveLength(2);
  });
  it("rejects quantity overflow", () => {
    expect(() => addScannedProduct([{ id: 0, product: "7", quantity: String(MAX_QUANTITY) }], product, 1)).toThrow();
  });
  it("rejects a 101st product", () => {
    const lines = Array.from({ length: 100 }, (_, id) => ({ id, product: String(id + 100), quantity: "1" }));
    expect(() => addScannedProduct(lines, product, 101)).toThrow();
  });
});
