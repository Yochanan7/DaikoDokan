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
  daily_revenue: [], daily_sales: [], weekly_sales: [], monthly_sales: [], comparison: null,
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
