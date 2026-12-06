import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import DateFilters from "../components/DateFilters";
import { Feedback } from "../components/Feedback";
import { read, withFilters } from "../services/business";
import { useResource } from "../services/useResource";
import Analytics from "./Analytics";
import Stories from "./Stories";

export default function Dashboard() {
  const { shops } = useOutletContext();
  const [dates, setDates] = useState({});
  const analytics = useResource(shops.length ? withFilters("analytics/summary/", dates) : null, read);
  const stories = useResource(shops.length ? withFilters("analytics/stories/", dates) : null, read);

  return (
    <div className="stack page">
      <div className="section-head">
        <div><h1>Business overview</h1><p>Sales and insights across your accessible shops.</p></div>
        {shops.length > 0 && <DateFilters key={JSON.stringify(dates)} dates={dates} apply={setDates} />}
      </div>
      {shops.length ? (
        <>
          <Feedback loading={analytics.loading} error={analytics.error} retry={analytics.refresh} />
          {analytics.data && <Analytics data={analytics.data} />}
          <Feedback loading={stories.loading} error={stories.error} retry={stories.refresh} />
          {stories.data && <Stories data={stories.data} />}
        </>
      ) : (
        <section className="panel stack">
          <h2>Set up your first shop</h2>
          <p>Once you record sales, revenue, trends, and business insights will appear here.</p>
          <Link className="button self-start" to="/catalog">Create a shop</Link>
        </section>
      )}
    </div>
  );
}
