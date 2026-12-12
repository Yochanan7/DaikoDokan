import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import QuickSales from "./QuickSales";

const retail = { id: 1, name: "Rice", price: "12.25", menu_category: "" };

it("leaves the till unchanged for a retail-only shop", () => {
  expect(renderToStaticMarkup(<QuickSales products={[retail]} />)).toBe("");
});

it("offers categorized products at the exact catalog price once per category", () => {
  const menu = [
    retail,
    { id: 2, name: "Milk tea", price: "20.50", menu_category: "Drinks" },
    { id: 3, name: "Coffee", price: "40.00", menu_category: "Drinks" },
  ];
  const html = renderToStaticMarkup(<QuickSales products={menu} disabled />);
  expect(html).not.toContain("Rice");
  expect(html).toContain("Milk tea");
  expect(html).toContain("20.50");
  expect(html.match(/Drinks<\/button>/g)).toHaveLength(1);
  expect(html.match(/disabled=""/g)).toHaveLength(2);
});
