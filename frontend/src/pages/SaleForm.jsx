import { useRef, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Feedback } from "../components/Feedback";
import { MAX_QUANTITY, money, saleItems, saleTotal, write } from "../services/business";

export default function SaleForm({ shop, products, onRecord }) {
  const nextLine = useRef(1);
  const [lines, setLines] = useState([{ id: 0, product: "", quantity: "1" }]);
  const [state, setState] = useState({});
  let estimate = null;
  try {
    estimate = saleTotal(saleItems(lines, products).map((line) => ({
      ...line, unit_price: products.find(({ id }) => id === line.product).price,
    })));
  } catch {
    // An incomplete line has no estimated total yet.
  }

  function update(id, field, value) {
    setLines((previous) => previous.map((line) => line.id === id ? { ...line, [field]: value } : line));
  }

  async function submit(event) {
    event.preventDefault();
    let items;
    try {
      items = saleItems(lines, products);
    } catch (error) {
      setState({ error: error.message });
      return;
    }

    setState({ pending: true });
    try {
      const saved = await write("sales/", { shop: shop.id, items });
      setLines([{ id: nextLine.current++, product: "", quantity: "1" }]);
      setState({});
      onRecord(`Sale #${saved.id} recorded.`);
    } catch (error) {
      setState({ error });
    }
  }

  return (
    <section className="panel stack">
      <h2>Record a sale</h2>
      <Feedback error={state.error} />
      <form className="stack" onSubmit={submit}>
        <fieldset className="stack sale-lines" disabled={state.pending}>
          <legend className="sr-only">Sale items</legend>
          {lines.map((line, index) => (
            <div className="sale-line" key={line.id}>
              <label>{`Product ${index + 1}`}<select required value={line.product}
                onChange={(event) => update(line.id, "product", event.target.value)}>
                <option value="">Choose a product</option>
                {products.map((product) => (
                  <option key={product.id} value={product.id}>{product.name} · {money(product.price)}</option>
                ))}
              </select></label>
              <label>{`Quantity ${index + 1}`}<input type="number" min="1" max={MAX_QUANTITY} step="1" required value={line.quantity}
                onChange={(event) => update(line.id, "quantity", event.target.value)} /></label>
              {lines.length > 1 && <button className="button secondary" type="button" aria-label={`Remove item ${index + 1}`}
                onClick={() => setLines((previous) => previous.filter(({ id }) => id !== line.id))}><Trash2 size={17} aria-hidden="true" /></button>}
            </div>
          ))}
          {lines.length < 100 && <button type="button" className="button secondary self-start"
            onClick={() => {
              const id = nextLine.current++;
              setLines((previous) => [...previous, { id, product: "", quantity: "1" }]);
            }}><Plus size={17} aria-hidden="true" />Add another product</button>}
        </fieldset>
        <div className="section-head">
          <p>Estimated total <strong>{estimate === null ? "—" : money(estimate)}</strong></p>
          <button className="button" disabled={state.pending}>{state.pending ? "Recording…" : "Record sale"}</button>
        </div>
      </form>
    </section>
  );
}
