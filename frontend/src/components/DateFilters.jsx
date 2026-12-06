export default function DateFilters({ dates, apply }) {
  function submit(event) {
    event.preventDefault();
    apply(Object.fromEntries(new FormData(event.currentTarget)));
  }

  return (
    <form className="filter-row" onSubmit={submit}>
      <label>From<input type="date" name="start_date" defaultValue={dates.start_date} /></label>
      <label>To<input type="date" name="end_date" defaultValue={dates.end_date} /></label>
      <button className="button" type="submit">Apply dates</button>
      {(dates.start_date || dates.end_date) &&
        <button className="button secondary" type="button" onClick={() => apply({})}>Clear dates</button>}
    </form>
  );
}
