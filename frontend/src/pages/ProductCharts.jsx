import "../styles/sales-stock.css";
import { useOutletContext as useStockShop } from "react-router-dom";
import { useResource as useStockResource } from "../services/useResource";
import { read as readStock, LOW_STOCK as stockLimit } from "../services/business";
import { lazy, Suspense } from "react";
import { Feedback } from "../components/Feedback";

import { quantity, unitsLabel } from "../services/business";
import { productVisuals } from "../services/visualization";

const RevenueDonut = lazy(() => import("./RevenueDonut"));


export default function ProductCharts({ ranking, bestSellerId }) {
  const { byUnits } = productVisuals(ranking);
  const { shop } = useStockShop() ?? {};

  const inventory = useStockResource(
    shop ? `inventory/?shop=${shop.id}` : null,
    readStock
  );

  return (
    <>
      <SalesAndStock sales={byUnits} bestSellerId={bestSellerId} />
      <section className="panel stack">
        <h2>Revenue contribution by product</h2>
        {byUnits.length ? (
          <Suspense fallback={<Feedback loading />}>
            <RevenueDonut
              ranking={byUnits}
              inventory={inventory.loading || inventory.error
                ? []
                : (inventory.data ?? []).filter(
                    p => String(p.shop) === String(shop?.id)
                  )}
            />
          </Suspense>
        ) : (
          <p>No product revenue to divide into shares for this date range.</p>
        )}
      </section>
    </>
  );
}

function ProductList({ products, render }) {
  return (
    <>
      <div className="ss-list">
        {products.slice(0, 5).map(render)}
      </div>
      {products.length > 5 && (
        <details className="ss-more">
          <summary>
            Show {quantity(products.length - 5)} more
            {products.length === 6 ? " product" : " products"}
          </summary>
          <div className="ss-list">
            {products.slice(5).map(render)}
          </div>
        </details>
      )}
    </>
  );
}

function SalesAndStock({ sales, bestSellerId }) {
  const { shop } = useStockShop() ?? {};

  const inventory = useStockResource(
    shop ? `inventory/?shop=${shop.id}` : null,
    readStock
  );

  const products = (inventory.data ?? [])
    .filter(p => String(p.shop) === String(shop?.id))
    .sort((a, b) =>
      (a.stock_quantity ?? Infinity) -
      (b.stock_quantity ?? Infinity)
    );

  const demand = new Map(
    sales.map(p => [String(p.product_id), Number(p.total_units)])
  );

  const alerts = inventory.loading || inventory.error
    ? []
    : products
      .filter(p =>
        p.stock_quantity != null &&
        Number(p.stock_quantity) <= stockLimit &&
        (demand.get(String(p.id)) ?? 0) > 0
      )
      .map(p => ({
        ...p,
        sold: demand.get(String(p.id)),
        stock: Number(p.stock_quantity)
      }))
      .sort((a, b) =>
        Number(b.stock === 0) - Number(a.stock === 0) ||
        b.sold - a.sold ||
        a.stock - b.stock
      )
      .slice(0, 2);

  const maximum = Math.max(
    1, ...sales.map(p => Number(p.total_units))
  );

  const stockScale = Math.max(
    10, ...products.map(p => Number(p.stock_quantity ?? 0))
  );

  return (
    <section className="ss-section">
      <h2>Sales and stock</h2>

      {alerts.length > 0 && (
        <div className="ss-alerts">
          {alerts.map(p => (
            <div key={p.id}
              className={`ss-alert ${p.stock === 0 ? "critical" : "warning"}`}>
              <strong>
                Restock {p.name} {p.stock === 0 ? "now" : "next"}
              </strong>
              <p>
                {String(p.id) === String(bestSellerId)
                  ? "Your top seller"
                  : p.name}
                {" ("}{quantity(p.sold)} sold{") "}
                {p.stock === 0
                  ? "has none left."
                  : `has only ${quantity(p.stock)} left.`}
              </p>
            </div>
          ))}
        </div>
      )}

      <div className="ss-grid">
        <section className="panel ss-card">
          <header>
            <h2>Products by units sold</h2>
            <p>Best sellers first</p>
          </header>

          {!sales.length && (
            <p>No products sold in this date range.</p>
          )}

          <ProductList products={sales} render={p => (
            <div className="ss-row" key={p.product_id}>
              <div className="ss-row-head">
                <strong>{p.product__name}</strong>
                <strong>{unitsLabel(p.total_units)}</strong>
              </div>
              <div className="ss-sales-track" aria-hidden="true">
                <div
                  className={`bar-fill ${String(p.product_id) === String(bestSellerId) ? "success" : "analytics"}`}
                  style={{
                    width: `${Number(p.total_units) / maximum * 100}%`
                  }}
                />
              </div>
            </div>
          )} />
        </section>

        <section className="panel ss-card">
          <header>
            <h2>Remaining stock by product</h2>
            <p>
              Most urgent first. Low is {stockLimit} or fewer.
              {stockScale === 10
                ? " One block is one unit."
                : " Blocks show relative stock levels."}
            </p>
          </header>

          <Feedback
            loading={inventory.loading}
            error={inventory.error}
            retry={inventory.refresh}
          />

          {!inventory.loading && !inventory.error && (
            <>
              {!products.length && <p>No inventory available.</p>}

              <ProductList products={products} render={p => {
                const tracked = p.stock_quantity != null;
                const stock = Number(p.stock_quantity ?? 0);
                const tone = !tracked ? "untracked"
                  : stock === 0 ? "critical"
                  : stock <= stockLimit ? "warning"
                  : "healthy";

                const status = !tracked ? "Not tracked"
                  : stock === 0 ? "Out of stock"
                  : stock <= stockLimit ? "Low"
                  : "In stock";

                return (
                  <div className="ss-row" key={p.id}>
                    <div className="ss-row-head">
                      <strong>{p.name}</strong>
                      <div className="ss-stock-label">
                        {tracked && <strong>{unitsLabel(stock)}</strong>}
                        <span className={`ss-status ${tone}`}>
                          {status}
                        </span>
                      </div>
                    </div>

                    <div className={`ss-blocks ${tone}`} aria-hidden="true">
                      {Array.from({ length: 10 }, (_, i) => {
                        const fill = tracked
                          ? Math.max(0, Math.min(1,
                              stock / stockScale * 10 - i))
                          : 0;

                        return (
                          <span key={i}>
                            <i style={{ width: `${fill * 100}%` }} />
                          </span>
                        );
                      })}
                    </div>
                  </div>
                );
              }} />
            </>
          )}
        </section>
      </div>
    </section>
  );
}
