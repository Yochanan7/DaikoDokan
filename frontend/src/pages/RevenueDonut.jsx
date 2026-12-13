import { useState } from "react";
import { money, quantity, LOW_STOCK } from "../services/business";
import "../styles/revenue-table.css";

export default function RevenueDonut({
  ranking = [],
  inventory = []
}) {
  const [expanded, setExpanded] = useState(false);

  const stockById = new Map(
    inventory.map(p => [String(p.id), p.stock_quantity])
  );

  const products = ranking.map(p => ({
    id: p.product_id,
    name: p.product__name,
    revenue: Number(p.total_revenue),
    units: Number(p.total_units),
    stock: stockById.get(String(p.product_id))
  }))
    .filter(p => Number.isFinite(p.revenue) && p.revenue > 0)
    .sort((a, b) => b.revenue - a.revenue);

  const total = products.reduce((sum, p) => sum + p.revenue, 0);
  const totalUnits = products.reduce((sum, p) => sum + p.units, 0);
  const maximum = Math.max(1, ...products.map(p => p.revenue));

  if (!products.length) {
    return <p>No revenue data available.</p>;
  }

  const visible = expanded ? products : products.slice(0, 5);

  return (
    <div className="rt-wrapper">
      <div className="rt-scroll">
        <table className="rt-table">
          <thead>
            <tr>
              <th scope="col">Product</th>
              <th scope="col">Revenue</th>
              <th scope="col">Share of total</th>
              <th scope="col">Units sold</th>
              <th scope="col">Avg. price</th>
              <th scope="col">Stock</th>
            </tr>
          </thead>

          <tbody>
            {visible.map(p => {
              const share = p.revenue / total * 100;
              const stock = p.stock == null ? null : Number(p.stock);
              const tone = stock === 0 ? "critical"
                : stock <= LOW_STOCK ? "warning"
                : "healthy";

              return (
                <tr key={p.id}>
                  <td className="rt-product">{p.name}</td>
                  <td><strong>{money(p.revenue)}</strong></td>
                  <td>
                    <div className="rt-share">
                      <div className="rt-track" aria-hidden="true">
                        <span style={{
                          width: `${p.revenue / maximum * 100}%`
                        }} />
                      </div>
                      <span>{share < 0.1 ? "<0.1%" : `${share.toFixed(1)}%`}</span>
                    </div>
                  </td>
                  <td>{Number.isFinite(p.units) ? quantity(p.units) : "—"}</td>
                  <td>{p.units > 0 ? money(p.revenue / p.units) : "—"}</td>
                  <td>
                    {stock === null ? (
                      <span className="rt-muted">—</span>
                    ) : (
                      <span className={`rt-status ${tone}`}>
                        {stock === 0 ? "Sold out" : `${quantity(stock)} left`}
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>

          <tfoot>
            <tr>
              <th scope="row">Total</th>
              <td>{money(total)}</td>
              <td>100%</td>
              <td>{Number.isFinite(totalUnits) ? quantity(totalUnits) : "—"}</td>
              <td>—</td>
              <td>—</td>
            </tr>
          </tfoot>
        </table>
      </div>

      {products.length > 5 && (
        <button
          type="button"
          className="rt-expand"
          aria-expanded={expanded}
          onClick={() => setExpanded(v => !v)}
        >
          {expanded
            ? "Show fewer products"
            : `Show ${products.length - 5} more products`}
        </button>
      )}

      <p className="rt-note">
        Average price is based on recorded sales.
        Stock reflects current inventory.
        Bars compare revenue against the highest-earning product.
      </p>
    </div>
  );
}
