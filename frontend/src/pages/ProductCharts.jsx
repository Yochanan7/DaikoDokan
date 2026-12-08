import { lazy, Suspense } from "react";
import { Feedback } from "../components/Feedback";
import ValueBar from "../components/ValueBar";
import { money, quantity, unitsLabel } from "../services/business";
import { productVisuals } from "../services/visualization";

const RevenueDonut = lazy(() => import("./RevenueDonut"));
const VISIBLE_PRODUCTS = 5;

function RankedProducts({ data, field, format, title, highlightId }) {
  const extra = data.length - VISIBLE_PRODUCTS;
  const largest = Number(data[0]?.[field] ?? 0);

  function bars(products) {
    return products.map((product) => (
      <li key={product.product_id}>
        <ValueBar label={product.product__name} displayValue={format(product[field])}
          ratio={largest === 0 ? 0 : Number(product[field]) / largest}
          tone={product.product_id === highlightId ? "success" : "analytics"} />
      </li>
    ));
  }

  return (
    <section className="panel stack">
      <h2>{title}</h2>
      {data.length === 0 ? <p>No products sold in this date range.</p> : (
        <>
          <ol className="rank-list">{bars(data.slice(0, VISIBLE_PRODUCTS))}</ol>
          {extra > 0 && (
            <details className="chart-details">
              <summary>Show {quantity(extra)} more {extra === 1 ? "product" : "products"}</summary>
              <ol className="rank-list" start={VISIBLE_PRODUCTS + 1}>{bars(data.slice(VISIBLE_PRODUCTS))}</ol>
            </details>
          )}
        </>
      )}
    </section>
  );
}

export default function ProductCharts({ ranking, bestSellerId }) {
  const { byUnits, byRevenue, shares } = productVisuals(ranking);
  return (
    <>
      <div className="split chart-grid">
        <RankedProducts data={byUnits} field="total_units" format={unitsLabel} title="Products by units sold" highlightId={bestSellerId} />
        <RankedProducts data={byRevenue} field="total_revenue" format={money} title="Products by revenue" />
      </div>
      <section className="panel stack">
        <h2>Revenue contribution by product</h2>
        {shares.length ? (
          <Suspense fallback={<Feedback loading />}><RevenueDonut shares={shares} /></Suspense>
        ) : <p>No product revenue to divide into shares for this date range.</p>}
        {shares.some(({ id }) => id === "other") && <p>The five products with the most revenue are shown separately.</p>}
      </section>
    </>
  );
}
