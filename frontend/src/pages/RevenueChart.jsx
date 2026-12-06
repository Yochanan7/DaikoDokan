import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dateLabel, money } from "../services/business";

export default function RevenueChart({ rows }) {
  // Recharts needs numbers for drawing. Table and tooltip amounts use the original decimal strings.
  const points = rows.map((row) => ({ ...row, height: Number(row.total_revenue) }));
  return (
    <ResponsiveContainer width="100%" height={235} minWidth={0}>
      <AreaChart data={points} margin={{ top: 8, right: 16, bottom: 0, left: 4 }} accessibilityLayer>
        <CartesianGrid vertical={false} stroke="#e5e5e5" />
        <XAxis dataKey="day" tickFormatter={dateLabel} minTickGap={36} tick={{ fontSize: 12 }} />
        <YAxis tick={{ fontSize: 12 }} />
        <Tooltip labelFormatter={dateLabel} formatter={(_, __, item) => [money(item.payload.total_revenue), "Revenue"]} />
        <Area dataKey="height" type="linear" stroke="#171717" strokeWidth={2}
          fill="#ebebeb" dot={{ r: 3 }} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}
