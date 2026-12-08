import { lazy, Suspense, useState } from "react";
import { ArrowDownRight, ArrowUpRight, ChartNoAxesColumnIncreasing, Minus, Trophy } from "lucide-react";
import { Feedback } from "../components/Feedback";
import ValueBar from "../components/ValueBar";
import ProductCharts from "./ProductCharts";
import { dateLabel, money, quantity, unitsLabel } from "../services/business";

const RevenueChart = lazy(() => import("./RevenueChart"));

function Metric({ label, value }) {
  return <div className="metric"><dt>{label}</dt><dd>{value}</dd></div>;
}

const trends = {
  increasing: { icon: ArrowUpRight, tone: "success", label: "Revenue increased" },
  decreasing: { icon: ArrowDownRight, tone: "danger", label: "Revenue decreased" },
  stable: { icon: Minus, tone: "neutral", label: "Revenue unchanged" },
};

function Comparison({ comparison }) {
  if (!comparison) {
    return <p>Set both dates to compare revenue with the preceding period of the same length.</p>;
  }
  const { icon: Icon, tone, label } = trends[comparison.trend];

  const periods = [
    ["Previous period", comparison.previous_period, "neutral"],
    ["Current period", comparison.current_period, tone === "neutral" ? "analytics" : tone],
  ];
  const largest = Math.max(...periods.map(([, period]) => Number(period.total_revenue)));
  const growth = comparison.growth_percentage;
  const percent = growth === null ? null : `${Number(growth) > 0 ? "+" : ""}${growth}%`;

  return (
    <div className="stack">
      <div className="section-head">
        <span className={`badge ${tone}`}><Icon size={16} aria-hidden="true" />{label}{percent && ` · ${percent}`}</span>
        <p>Revenue change <strong>{money(comparison.revenue_difference)}</strong></p>
      </div>
      <ul className="comparison-bars" aria-label="Previous and current period revenue">
        {periods.map(([name, period, color]) => (
          <li key={name}>
            <ValueBar label={name} displayValue={money(period.total_revenue)}
              ratio={largest ? Number(period.total_revenue) / largest : 0} tone={color} />
            <p>{dateLabel(period.start_date)} to {dateLabel(period.end_date)}</p>
          </li>
        ))}
      </ul>
      {growth === null && <p>Percentage change is unavailable because the previous period had no revenue.</p>}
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

function ProductHighlight({ label, product, format, icon: Icon, tone }) {
  return (
    <div className={`panel product-highlight ${tone}`}>
      <Icon className={`highlight-icon ${tone}`} size={22} aria-hidden="true" />
      <dl>
        <dt>{label}</dt>
        <dd>{product ? <><strong>{product.product__name}</strong><span>{format(product)}</span></>
          : <span>No product sales in this date range.</span>}</dd>
      </dl>
    </div>
  );
}

function DailyRevenue({ rows }) {
  return (
    <section className="panel stack">
      <h2>Daily revenue</h2>
      {rows.length ? (
        <>
          <p>Recorded revenue in NPR by date in Nepal.</p>
          {rows.length === 1 && (
            <p><strong>{money(rows[0].total_revenue)}</strong> on {dateLabel(rows[0].day)}.
              One day of sales has been recorded in this date range.</p>
          )}
          <Suspense fallback={<Feedback loading />}><RevenueChart rows={rows} /></Suspense>
          <details className="chart-details">
            <summary>View daily revenue values</summary>
            <div className="table-scroll">
              <table aria-label="Daily revenue values">
                <thead><tr><th>Date</th><th>Revenue</th></tr></thead>
                <tbody>{rows.map((row) => (
                  <tr key={row.day}><th scope="row">{dateLabel(row.day)}</th><td>{money(row.total_revenue)}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </details>
        </>
      ) : <Feedback>No sales in this date range.</Feedback>}
    </section>
  );
}

export default function Analytics({ data, children }) {
  const performance = data.product_performance;

  return (
    <>
      <dl className="metric-grid">
        <Metric label="Total sales revenue" value={money(data.summary.total_revenue)} />
        <Metric label="Transactions" value={quantity(data.summary.total_transactions)} />
        <Metric label="Units sold" value={quantity(data.summary.total_units)} />
      </dl>
      <section className="split chart-grid" aria-label="Product highlights">
        <ProductHighlight label="Best-selling product" product={performance.highest_by_quantity}
          format={(product) => `${unitsLabel(product.total_units)} sold`} icon={Trophy} tone="success" />
        <ProductHighlight label="Highest-revenue product" product={performance.highest_by_revenue}
          format={(product) => `${money(product.total_revenue)} in sales`} icon={ChartNoAxesColumnIncreasing} tone="analytics" />
      </section>
      <ProductCharts ranking={data.product_ranking} bestSellerId={performance.highest_by_quantity?.product_id} />
      <DailyRevenue rows={data.daily_revenue} />
      <section className="panel stack">
        <h2>Previous-period comparison</h2>
        <Comparison comparison={data.comparison} />
      </section>
      {children}
      <Reporting data={data} />
    </>
  );
}
