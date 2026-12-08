import { stockState } from "./business";

const DONUT_PRODUCTS = 5;

export function productVisuals(products) {
  const byUnits = [...products].sort((a, b) => b.total_units - a.total_units || a.product_id - b.product_id);
  // API amounts are two-decimal strings. Use integer paisa for ordering and totals.
  const byRevenue = products.map((product) => ({
    ...product, paisa: BigInt(product.total_revenue.replace(".", "")),
  })).sort((a, b) => a.paisa === b.paisa ? a.product_id - b.product_id : a.paisa > b.paisa ? -1 : 1);
  const contributing = byRevenue.filter((product) => product.paisa > 0n);
  const total = contributing.reduce((sum, product) => sum + product.paisa, 0n);
  const shares = contributing.slice(0, DONUT_PRODUCTS).map((product) => ({
    id: product.product_id, name: product.product__name, revenue: product.total_revenue, paisa: product.paisa,
  }));

  if (contributing.length > DONUT_PRODUCTS) {
    const others = contributing.slice(DONUT_PRODUCTS);
    const paisa = others.reduce((sum, product) => sum + product.paisa, 0n);
    const revenue = `${paisa / 100n}.${String(paisa % 100n).padStart(2, "0")}`;
    shares.push({ id: "other", name: `Other products (${others.length})`, revenue, paisa });
  }

  return {
    byUnits,
    byRevenue,
    shares: shares.map(({ paisa, ...entry }) => ({
      ...entry,
      // A rounded label can be zero for a tiny share. Keep its chart value positive.
      percentage: Number((paisa * 1000n + total / 2n) / total) / 10,
    })),
  };
}

const stockGroups = [
  { tone: "success", label: "Healthy stock" },
  { tone: "warning", label: "Low stock" },
  { tone: "danger", label: "Out of stock" },
  { tone: "neutral", label: "Not tracked" },
];

export function stockDistribution(products) {
  const counts = { success: 0, warning: 0, danger: 0, neutral: 0 };
  for (const product of products) counts[stockState(product).tone] += 1;
  return stockGroups.map((group) => ({ ...group, count: counts[group.tone] }));
}
