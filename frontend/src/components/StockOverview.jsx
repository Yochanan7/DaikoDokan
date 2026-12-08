import { Link } from "react-router-dom";
import { quantity } from "../services/business";
import { stockDistribution } from "../services/visualization";

export default function StockOverview({ products, shopName, inventoryLink = false }) {
  const groups = stockDistribution(products);
  return (
    <section className="panel stack">
      <div className="section-head">
        <div><h2>Stock health</h2><p>Products in {shopName}</p></div>
        {inventoryLink && <Link className="text-link" to="/inventory">Open inventory</Link>}
      </div>
      {products.length === 0 ? <p>No products to show for this shop yet.</p> : (
        <>
          <div className="stock-strip" aria-hidden="true">
            {groups.filter(({ count }) => count > 0).map(({ tone, count }) => (
              <span className={`bar-fill ${tone}`} key={tone} style={{ flexGrow: count }} />
            ))}
          </div>
          <dl className="stock-legend">
            {groups.map(({ tone, label, count }) => (
              <div className={`stock-category ${tone}`} key={tone}>
                <dt><span className={`chart-key bar-fill ${tone}`} aria-hidden="true" />{label}</dt>
                <dd>{quantity(count)}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </section>
  );
}
