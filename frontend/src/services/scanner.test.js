import { describe, expect, it } from "vitest";
import { applyMobileScans, pairingLink, scannerOrigin } from "./scanner";
import { saleItems, saleTotal } from "./business";

const blank = { id: 0, quantity: "1", product: "" };
const rice = { id: 7, name: "Rice", price: "25.50" };
const tea = { id: 8, name: "Tea", price: "10.00" };

describe("mobile scanner", () => {
  it("uses an HTTPS origin or development loopback and keeps the claim token in the fragment", () => {
    const pairing = { id: "pair-id", claim_token: "secret" };
    expect(pairingLink("https://shop.example", pairing)).toBe("https://shop.example/#scanner=pair-id.secret");
    expect(pairingLink("http://127.0.0.1:5173", pairing)).toBe("http://127.0.0.1:5173/#scanner=pair-id.secret");
    expect(() => pairingLink("http://192.0.2.5:5173", pairing)).toThrow(/HTTPS/);
  });

  it("uses an explicit public origin and rejects origins with paths or credentials", () => {
    expect(scannerOrigin("https://internal.example", "https://phone.example")).toBe("https://phone.example");
    expect(scannerOrigin("https://shop.example", "")).toBe("https://shop.example");
    expect(() => scannerOrigin("https://shop.example", "https://phone.example/private")).toThrow(/only scheme/);
    expect(() => scannerOrigin("https://shop.example", "http://phone.example")).toThrow(/HTTPS/);
  });

  it("adds products from a poll in order, increments intentional repeats, and produces the bill total", () => {
    const result = applyMobileScans([blank], [
      { id: "101", barcode: "001", product: rice },
      { id: "102", barcode: "001", product: rice },
      { id: "103", barcode: "002", product: tea },
    ], 1);
    const items = saleItems(result.lines, [...result.products.values()]);
    expect(items).toEqual([{ product: 7, quantity: 2 }, { product: 8, quantity: 1 }]);
    expect(saleTotal(items.map((line) => ({ ...line, unit_price: result.products.get(line.product).price })))).toBe("61.00");
    expect(result.notices[1]).toMatchObject({ lineId: 0, tone: "success", text: "Rice added · quantity 2" });
    expect(blank.product).toBe("");
  });

  it("reports unknown products without changing the draft", () => {
    const result = applyMobileScans([blank], [{ id: "104", barcode: "0099", product: null }], 1);
    expect(result.lines).toEqual([blank]);
    expect(result.notices).toEqual([{ id: "104", barcode: "0099", tone: "warning", text: "Barcode 0099 is not registered in this shop." }]);
  });
});
