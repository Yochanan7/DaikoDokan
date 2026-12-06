import { Lightbulb } from "lucide-react";

function Story({ story }) {
  return <article className="story"><h3>{story.title}</h3><p>{story.message}</p></article>;
}

export default function Stories({ data }) {
  const stories = [data.sales, data.comparison, ...data.products, ...Object.values(data.periods)];

  return (
    <section className="panel stack">
      <h2>Business insights</h2>
      <div className="story-grid">
        {stories.map((story, index) => <Story key={`${story.code}-${index}`} story={story} />)}
      </div>
      <div className="recommendations stack">
        <h3><Lightbulb size={19} aria-hidden="true" /> Recommendations</h3>
        {data.recommendations.length ? (
          <ul>{data.recommendations.map((story) => <li key={story.code}><Story story={story} /></li>)}</ul>
        ) : <p>No recommendations for this period yet.</p>}
      </div>
    </section>
  );
}
