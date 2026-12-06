import { useState } from "react";
import { apiRequest } from "../services/api";
import { money, quantity } from "../services/business";
import { Feedback } from "../components/Feedback";

export default function CSVImport({ shop, onImport }) {
  const [state, setState] = useState({});

  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    if (!data.get("same_day_policy")) data.delete("same_day_policy");
    data.set("shop", String(shop.id));
    setState({ pending: true });

    try {
      const result = await apiRequest("sales/import/", { method: "POST", body: data });
      form.reset();
      setState({});
      onImport(`Imported ${quantity(result.sales_created)} sales and ${quantity(result.items_created)} items for ${money(result.total_revenue)}.`);
    } catch (error) {
      setState({ error });
    }
  }

  return (
    <section className="panel stack">
      <h2>Import sales CSV</h2>
      <p>Use these column headers: <code>sale_ref,date,product_id,quantity,unit_price</code>.
        Use YYYY-MM-DD dates and one reference per transaction. Look up IDs under Shops &amp; products.</p>
      <p>Imports with a previously used sale reference are rejected. Maximum 1 MB and 1,000 rows.</p>
      <Feedback error={state.error} />
      <form className="stack" onSubmit={submit}>
        <label>CSV file<input type="file" name="file" accept=".csv,text/csv" required /></label>
        <label>For sales on the day stock tracking started<select name="same_day_policy" defaultValue="">
          <option value="">Ask if needed</option>
          <option value="historical">Leave stock unchanged</option>
          <option value="deduct">Deduct these sales from stock</option>
        </select></label>
        <button className="button self-start" disabled={state.pending}>{state.pending ? "Importing…" : "Import CSV"}</button>
      </form>
    </section>
  );
}
