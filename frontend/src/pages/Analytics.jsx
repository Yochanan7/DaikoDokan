import { lazy, Suspense, useState } from "react";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { Feedback } from "../components/Feedback";
import { dateLabel, money, quantity } from "../services/business";

const RevenueChart = lazy(() => import("./RevenueChart"));

function Metric({ label, value }) {
  return <div className="metric"><dt>{label}</dt><dd>{value}</dd></div>;
}

const trends = {
  increasing: { icon: ArrowUpRight, tone: "success", label: "Revenue increased" },
  decreasing: { icon: ArrowDownRight, tone: "warning", label: "Revenue decreased" },
  stable: { icon: Minus, tone: "neutral", label: "Revenue unchanged" },
};

function Comparison({ comparison }) {
  if (!comparison) {
    return <p>Set both dates to compare revenue with the preceding period of the same length.</p>;
  }
  const { icon: Icon, tone, label } = trends[comparison.trend];

  return (
    <div className="stack">
      <span className={`badge self-start ${tone}`}><Icon size={16} aria-hidden="true" />{label}</span>
      <dl className="metric-grid">
        <Metric label="Previous period" value={money(comparison.previous_period.total_revenue)} />
        <Metric label="Revenue change" value={money(comparison.revenue_difference)} />
        <Metric label="Percentage change" value={comparison.growth_percentage === null ? "—" : `${comparison.growth_percentage}%`} />
      </dl>
      <p>{dateLabel(comparison.previous_period.start_date)} to {dateLabel(comparison.previous_period.end_date)}
        {comparison.growth_percentage === null ? " · Previous period had no revenue." : ""}</p>
    </div>
  );
}

function Reporting({ data }) {
  const [period, setPeriod] = useState("daily");
  const rows = data[`${period}_sales`];

  return (
    <section className="panel stack">
      <div className="section-head">
        <h2>Sales report</h2>
        <label>Group by<select value={period} onChange={(event) => setPeriod(event.target.value)}>
          <option value="daily">Day</option><option value="weekly">Week</option><option value="monthly">Month</option>
        </select></label>
      </div>
      {rows.length === 0 ? <Feedback>No sales to report.</Feedback> : (
        <div className="table-scroll">
          <table aria-label="Sales report by period">
            <thead><tr><th>Period start</th><th>Revenue</th><th>Transactions</th><th>Units</th></tr></thead>
            <tbody>{rows.map((row) => (
              <tr key={row.period}>
                <th scope="row">{dateLabel(row.period)}</th><td>{money(row.total_revenue)}</td>
                <td>{quantity(row.total_transactions)}</td><td>{quantity(row.total_units)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function Analytics({ data }) {
  const performance = data.product_performance;
  const products = [
    ["Most units sold", performance.highest_by_quantity],
    ["Fewest units sold", performance.lowest_by_quantity],
  ];

  return (
    <>
      <dl className="metric-grid">
        <Metric label="Total sales revenue" value={money(data.summary.total_revenue)} />
        <Metric label="Transactions" value={quantity(data.summary.total_transactions)} />
        <Metric label="Units sold" value={quantity(data.summary.total_units)} />
      </dl>
      <div className="split analytics-split">
        <section className="panel stack">
          <h2>Daily revenue</h2>
          {data.daily_revenue.length ? (
            <Suspense fallback={<Feedback loading />}><RevenueChart rows={data.daily_revenue} /></Suspense>
          ) : <Feedback>No sales in this date range.</Feedback>}
        </section>
        <section className="panel stack">
          <h2>Product performance</h2>
          <p>Based on products with recorded sales.</p>
          <dl className="stack">
            {products.map(([label, product]) => (
              <div className="product-stat" key={label}>
                <dt>{label}</dt>
                <dd>{product ? <><strong>{product.product__name}</strong><span>{quantity(product.total_units)} units · {money(product.total_revenue)}</span></> : "—"}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
      <section className="panel stack">
        <h2>Previous-period comparison</h2>
        <Comparison comparison={data.comparison} />
      </section>
      <Reporting data={data} />
    </>
  );
}
