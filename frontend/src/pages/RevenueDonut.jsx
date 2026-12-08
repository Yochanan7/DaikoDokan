import { Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { money } from "../services/business";

// Product colours identify categories. The final neutral colour is reserved for the grouped slice.
const productColors = ["#1756a9", "#7843a3", "#08766d", "#a22967", "#64691e"];
const shareLabel = (percentage) => percentage === 0 ? "<0.1%" : `${percentage.toFixed(1)}%`;

export default function RevenueDonut({ shares }) {
  const slices = shares.map((entry, index) => ({
    ...entry,
    value: Number(entry.revenue),
    fill: entry.id === "other" ? "#616b79" : productColors[index],
  }));

  return (
    <div className="donut-layout">
      <ResponsiveContainer width="100%" height={190} minWidth={0}>
        <PieChart accessibilityLayer title="Revenue contribution by product">
          <Pie data={slices} dataKey="value" nameKey="name" innerRadius="50%" outerRadius="88%"
            stroke="#fff" strokeWidth={2} isAnimationActive={false} />
          <Tooltip formatter={(_, name, item) => [`${money(item.payload.revenue)} · ${shareLabel(item.payload.percentage)}`, name]} />
        </PieChart>
      </ResponsiveContainer>
      <ul className="donut-legend" role="list" aria-label="Revenue contribution amounts">
        {slices.map((entry) => (
          <li key={entry.id}>
            <span className="chart-key" aria-hidden="true" style={{ backgroundColor: entry.fill }} />
            <span>{entry.name}<small>{money(entry.revenue)}</small></span>
            <strong>{shareLabel(entry.percentage)}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}
