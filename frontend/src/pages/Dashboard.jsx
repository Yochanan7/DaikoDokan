import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import DateFilters from "../components/DateFilters";
import { Feedback } from "../components/Feedback";
import StockOverview from "../components/StockOverview";
import { read, withFilters } from "../services/business";
import { useResource } from "../services/useResource";
import Analytics from "./Analytics";
import Stories from "./Stories";

export default function Dashboard() {
  const { shop, shops } = useOutletContext();
  const [dates, setDates] = useState({});
  const analytics = useResource(shop ? withFilters("analytics/summary/", { ...dates, shop: shop.id }) : null, read);
  const stories = useResource(shop ? withFilters("analytics/stories/", { ...dates, shop: shop.id }) : null, read);

  const inventory = useResource(shop ? `inventory/?shop=${shop.id}` : null, read);
  const stock = inventory.data?.filter((product) => product.shop === shop.id);

  const insights = (
    <>
      <Feedback loading={stories.loading} error={stories.error} retry={stories.refresh} />
      {stories.data && <Stories data={stories.data} />}
    </>
  );

  return (
    <div className="stack page">
      <div className="section-head">
        <div><h1>Business overview</h1><p>{shop ? `Sales and insights for ${shop.name}.` : "Select a shop to see sales."}</p></div>
        {shops.length > 0 && <DateFilters key={JSON.stringify(dates)} dates={dates} apply={setDates} />}
      </div>
      {shops.length ? (
        <>
          <Feedback loading={analytics.loading} error={analytics.error} retry={analytics.refresh} />
          {analytics.data && <Analytics data={analytics.data}>{insights}</Analytics>}
          {analytics.error && insights}
          <Feedback loading={inventory.loading} error={inventory.error} retry={inventory.refresh} />
          {stock && <StockOverview products={stock} shopName={shop.name} inventoryLink />}
        </>
      ) : (
        <section className="panel stack">
          <h2>Set up your first shop</h2>
          <p>Once you record sales, revenue, trends, and business insights will appear here.</p>
          <Link className="button self-start" to="/settings">Create a shop</Link>
        </section>
      )}
    </div>
  );
}
