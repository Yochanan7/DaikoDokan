import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dateLabel, money } from "../services/business";

const shortDate = new Intl.DateTimeFormat("en-NP", {
  month: "short", day: "numeric", timeZone: "Asia/Kathmandu",
});
const compactNumber = new Intl.NumberFormat("en-NP", { notation: "compact", maximumFractionDigits: 1 });

export default function RevenueChart({ rows }) {
  // Use actual date spacing. Convert amounts to numbers only for chart geometry.
  const points = rows.map((row) => ({ ...row, time: Date.parse(row.day), height: Number(row.total_revenue) }));
  const single = points.length === 1;
  const time = points[0].time;
  const day = 86_400_000;

  return (
    <ResponsiveContainer width="100%" height={250} minWidth={0}>
      <LineChart data={points} margin={{ top: 12, right: 15, bottom: 0, left: 0 }}
        accessibilityLayer title="Daily revenue in Nepalese rupees">
        <CartesianGrid vertical={false} stroke="#e5e5e5" />
        <XAxis dataKey="time" type="number" scale="time"
          domain={single ? [time - day, time + day] : ["dataMin", "dataMax"]}
          ticks={single ? [time] : undefined} tickCount={5}
          tickFormatter={(value) => shortDate.format(value)} minTickGap={20} tick={{ fontSize: 12 }} />
        <YAxis width={48} domain={[0, (max) => Math.max(1, max)]}
          tickFormatter={(value) => compactNumber.format(value)} tick={{ fontSize: 12 }} />
        <Tooltip labelFormatter={dateLabel} formatter={(_, __, item) => [money(item.payload.total_revenue), "Revenue"]} />
        <Line dataKey="height" name="Revenue" type="linear" stroke="var(--color-analytics)" strokeWidth={2}
          dot={single ? { r: 6, fill: "var(--color-analytics)", stroke: "#fff", strokeWidth: 2 } : { r: 3 }}
          isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}
