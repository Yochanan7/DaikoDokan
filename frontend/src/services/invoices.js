export const stockLimit = 2147483647;

export function parseAmount(value, signed = false) {
  const text = String(value ?? "").trim();
  if (!(signed ? /^-?\d{1,23}(\.\d{1,2})?$/ : /^\d{1,23}(\.\d{1,2})?$/).test(text)) return null;
  const [whole, decimals = ""] = text.replace(/^-/, "").split(".");
  const amount = BigInt(whole) * 100n + BigInt(decimals.padEnd(2, "0"));
  return text.startsWith("-") ? -amount : amount;
}

export function parseQuantity(value) {
  const text = String(value ?? "").trim();
  if (!/^\d{1,10}$/.test(text)) return null;
  const quantity = Number(text);
  return quantity > 0 && quantity <= stockLimit ? quantity : null;
}

export function prepareInvoice(lines, catalog) {
  const products = new Map(catalog.map((product) => [String(product.id), product]));
  const additions = new Map();
  for (const line of lines) {
    const quantity = parseQuantity(line.quantity);
    if (line.product && quantity !== null) {
      additions.set(line.product, (additions.get(line.product) ?? 0) + quantity);
    }
  }
  return lines.map((line) => {
    const product = products.get(line.product);
    const quantity = parseQuantity(line.quantity);
    const unitCost = parseAmount(line.unit_cost);
    const lineTotal = parseAmount(line.line_total);
    const newStock = product?.stock_quantity == null ? null : product.stock_quantity + (additions.get(line.product) ?? 0);
    let error = "";
    if (!line.name.trim()) error = "Enter the invoice product name.";
    else if (!product) error = line.match === "uncertain" ? "Uncertain match. Choose a product." : "Unmatched. Choose a product.";
    else if (newStock === null) error = "Initialize stock in Inventory.";
    else if (quantity === null) error = "Enter a positive whole quantity.";
    else if (unitCost === null || lineTotal === null) error = "Enter valid purchase amounts.";
    else if (BigInt(quantity) * unitCost !== lineTotal) error = "Line total must equal quantity × purchase cost.";
    else if (newStock > stockLimit) error = "Expected stock exceeds the inventory limit.";

    return {
      product, newStock, lineTotal, error,
      payload: error ? null : {
        name: line.name.trim(), product: product.id, quantity,
        unit_cost: line.unit_cost.trim(), line_total: line.line_total.trim(),
        expected_stock: product.stock_quantity, revision: product.revision,
      },
    };
  });
}
