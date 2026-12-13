import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AuthContext } from "../auth/useAuth";
import RequireAuth from "../auth/RequireAuth";
import Analytics from "./Analytics";
import Stories from "./Stories";

const empty = {
  summary: { total_revenue: "0.00", total_units: 0, total_transactions: 0 },
  product_performance: { highest_by_quantity: null, lowest_by_quantity: null },
  product_ranking: [], daily_revenue: [], daily_sales: [], weekly_sales: [], monthly_sales: [], comparison: null,
};

function securedPage(session) {
  return renderToStaticMarkup(
    <AuthContext.Provider value={session}>
      <MemoryRouter initialEntries={["/sales"]}>
        <Routes>
          <Route element={<RequireAuth />}>
            <Route path="/sales" element={<h1>Protected sales</h1>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

describe("Phase 5 views", () => {
  it("holds back business content while restoring or when missing a session", () => {
    expect(securedPage({ loading: true })).toContain("Loading");
    expect(securedPage({ user: null })).not.toContain("Protected sales");
    expect(securedPage({ user: { username: "staff", canAccessBusiness: false } }))
      .toContain("Business access unavailable");
    expect(securedPage({ user: { username: "owner", canAccessBusiness: true } }))
      .toContain("Protected sales");
  });

  it("renders empty reporting as zero revenue and explains missing sales", () => {
    const html = renderToStaticMarkup(<Analytics data={empty} />);
    expect(html).toContain("Total sales revenue");
    expect(html).toContain("0.00");
    expect(html).toContain("No sales in this date range.");
    expect(html).toContain("No sales to report.");
  });

  it("uses backend product rankings and recommendation copy", () => {
    const rice = { product__name: "Rice", total_units: 3, total_revenue: "30.00" };
    const html = renderToStaticMarkup(<Analytics data={{
      ...empty, summary: { total_revenue: "30.00", total_units: 3, total_transactions: 1 },
      product_performance: { highest_by_quantity: rice, lowest_by_quantity: rice },
    }} />);
    expect(html).toContain("Rice");
    expect(html).toContain("30.00");

    const story = { code: "sample", title: "Recorded trend", message: "Three units were sold." };
    const recommendation = { code: "recommendation", title: "Review product sales", message: "Monitor the revenue contribution of Rice." };
    const insights = renderToStaticMarkup(<Stories data={{
      sales: story, comparison: story, products: [], periods: {}, recommendations: [recommendation],
    }} />);
    expect(insights).toContain(story.message);
    expect(insights).toContain(recommendation.message);
  });
});

describe("dashboard chart states", () => {
  const day = "2026-12-07";
  const current = { start_date: day, end_date: day, total_revenue: "12.50" };
  const previous = { start_date: "2026-12-06", end_date: "2026-12-06", total_revenue: "25.00" };

  it("states the exact daily revenue when the line has one point", () => {
    const html = renderToStaticMarkup(<Analytics data={{
      ...empty, daily_revenue: [{ day, total_revenue: "12.50" }],
    }} />);
    expect(html).toContain("One day of sales has been recorded");
    expect(html).toContain("View daily revenue values");
    expect(html).toContain("12.50");
  });

  it("labels both comparison periods and shows the signed percentage decline", () => {
    const html = renderToStaticMarkup(<Analytics data={{
      ...empty, comparison: { previous_period: previous, current_period: current,
        revenue_difference: "-12.50", growth_percentage: "-50.00", trend: "decreasing" },
    }} />);
    expect(html).toContain("Previous and current period revenue");
    expect(html).toContain("Revenue decreased");
    expect(html).toContain("-50.00%");
    expect(html).toContain("badge danger");
  });

  it("explains an undefined percentage when the previous period has no revenue", () => {
    const html = renderToStaticMarkup(<Analytics data={{
      ...empty, comparison: { previous_period: { ...previous, total_revenue: "0.00" }, current_period: current,
        revenue_difference: "12.50", growth_percentage: null, trend: "increasing" },
    }} />);
    expect(html).toContain("Revenue increased");
    expect(html).toContain("previous period had no revenue");
    expect(html).not.toContain("Infinity");
  });

  it("shows growth with a plus sign and displays a stable period at zero percent", () => {
    for (const [trend, change, label] of [
      ["increasing", "25.00", "+25.00%"],
      ["stable", "0.00", "0.00%"],
    ]) {
      const html = renderToStaticMarkup(<Analytics data={{
        ...empty, comparison: { previous_period: previous, current_period: previous,
          revenue_difference: "0.00", growth_percentage: change, trend },
      }} />);
      expect(html).toContain(label);
    }
  });
});

describe("dashboard hierarchy", () => {
  it("shows distinct API product leaders before rankings, then charts, stories, and reporting", () => {
    const mostSold = { product_id: 8, product__name: "Tea", total_units: 12, total_revenue: "60.00" };
    const highestRevenue = { product_id: 2, product__name: "Rice", total_units: 5, total_revenue: "100.00" };
    const html = renderToStaticMarkup(<Analytics data={{
      ...empty,
      product_performance: { highest_by_quantity: mostSold, highest_by_revenue: highestRevenue },
      product_ranking: [highestRevenue, mostSold],
    }}><h2>Business insights</h2></Analytics>);
    const sections = [
      "Total sales revenue", "Best-selling product", "Highest-revenue product",
      "Products by units sold", "Remaining stock by product", "Revenue contribution by product",
      "Daily revenue", "Previous-period comparison", "Business insights", "Sales report",
    ];
    const positions = sections.map((label) => html.indexOf(label));
    expect(positions.every((position) => position >= 0)).toBe(true);
    expect(positions).toEqual([...positions].sort((a, b) => a - b));
    expect(html.slice(positions[1], positions[2])).toContain("Tea");
    expect(html.slice(positions[2], positions[3])).toContain("Rice");
    expect(html.match(/bar-fill success/g)).toHaveLength(1);
    expect(html.match(/bar-fill analytics/g)).toHaveLength(1);
    expect(html).not.toContain("bar-fill danger");
  });
});
