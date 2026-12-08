import { describe, expect, it } from "vitest";
import { productVisuals, stockDistribution } from "./visualization";

const row = (product_id, total_units, total_revenue) => ({
  product_id, product__name: `Product ${product_id}`, total_units, total_revenue,
});

describe("product charts", () => {
  it("ranks units and revenue independently and orders ties by product ID", () => {
    const products = [row(2, 5, "2.00"), row(3, 2, "10.00"), row(1, 5, "2.00")];
    const { byUnits, byRevenue } = productVisuals(products);
    expect(byUnits.map((product) => product.product_id)).toEqual([1, 2, 3]);
    expect(byRevenue.map((product) => product.product_id)).toEqual([3, 1, 2]);
    expect(products[0].product_id).toBe(2);
  });

  it("groups smaller contributors into an exact total and excludes zero revenue", () => {
    const products = [
      row(1, 1, "5.00"), row(2, 1, "1.00"), row(3, 1, "1.00"), row(4, 1, "1.00"),
      row(5, 1, "1.00"), row(6, 1, "0.90"), row(7, 1, "0.10"), row(8, 1, "0.00"),
    ];
    const { shares } = productVisuals(products);
    expect(shares[0]).toMatchObject({ id: 1, revenue: "5.00", percentage: 50 });
    expect(shares.at(-1)).toEqual({
      id: "other", name: "Other products (2)", revenue: "1.00", percentage: 10,
    });
    expect(shares).toHaveLength(6);
  });

  it("keeps a sole contributor at 100% and suppresses a donut with no revenue", () => {
    expect(productVisuals([row(1, 3, "200.00")]).shares[0].percentage).toBe(100);
    expect(productVisuals([row(1, 3, "0.00")]).shares).toEqual([]);
    expect(productVisuals([]).shares).toEqual([]);
  });
});

describe("stock health", () => {
  it("counts products by status using the existing low-stock threshold", () => {
    const products = [0, null, 1, 5, 6, 20].map((stock_quantity) => ({ stock_quantity }));
    expect(stockDistribution(products).map(({ label, count }) => [label, count])).toEqual([
      ["Healthy stock", 2], ["Low stock", 2], ["Out of stock", 1], ["Not tracked", 1],
    ]);
  });
});
