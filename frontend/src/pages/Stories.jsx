import { Lightbulb } from "lucide-react";

function Story({ story }) {
  return <article className="story"><h3>{story.title}</h3><p>{story.message}</p></article>;
}

export default function Stories({ data }) {
  const supporting = [data.comparison, ...data.products, ...Object.values(data.periods)];

  return (
    <section className="panel stack insights-panel" aria-labelledby="business-insights">
      <h2 id="business-insights">Business insights</h2>
      <div className="split insights-grid">
        <Story story={data.sales} />
        <div className="recommendations stack">
          <h3><Lightbulb size={19} aria-hidden="true" /> Recommendations</h3>
          {data.recommendations.length ? (
            <ul>{data.recommendations.map((story) => (
              <li key={story.code}><strong>{story.title}</strong><p>{story.message}</p></li>
            ))}</ul>
          ) : <p>No recommendations for this period yet.</p>}
        </div>
      </div>
      <details className="chart-details">
        <summary>More about sales trends and products</summary>
        <div className="story-grid">
          {supporting.map((story, index) => <Story key={`${story.code}-${index}`} story={story} />)}
        </div>
      </details>
    </section>
  );
}
