import { useRef, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Feedback } from "../components/Feedback";
import StockBadge from "../components/StockBadge";
import StockOverview from "../components/StockOverview";
import { LOW_STOCK, MAX_QUANTITY, quantity, read, timestamp, wholeQuantity, write } from "../services/business";
import { beginOperation, finishOperation, operationRejected, pendingOperation } from "../services/operations";
import { useResource } from "../services/useResource";

const movementLabels = { opening: "Opening stock", restock: "Restock", sale: "Sale", adjustment: "Stocktake adjustment" };

function StockAction({ product, onUpdate }) {
  const [state, setState] = useState({});
  const initialize = product.stock_quantity === null;
  const minimum = initialize ? 0 : 1;
  const key = `daiko-restock:${product.shop}:${product.id}`;
  const [retry, setRetry] = useState(() => !initialize && pendingOperation(key));
  const busy = useRef(false);

  async function submit(event) {
    event.preventDefault();
    if (busy.current) return;
    const form = event.currentTarget;
    const count = wholeQuantity(new FormData(form).get("quantity"), minimum);
    if (count === null) {
      setState({ error: `Enter a whole quantity between ${minimum} and ${MAX_QUANTITY}.` });
      return;
    }
    busy.current = true;
    setState({ pending: true });
    const payload = { quantity: count };
    let operation;
    try {
      if (!initialize) {
        operation = beginOperation(key, String(count), retry);
        payload.operation_id = operation.id;
      }
      const updated = await write(`inventory/${product.id}/${initialize ? "initialize" : "restock"}/`, payload);
      if (updated?.id !== product.id || updated.shop !== product.shop) throw new Error("Missing stock confirmation.");
      if (operation) finishOperation(key, operation.id);
      setRetry(null);
      form.reset();
      setState({});
      onUpdate(updated, initialize ? "Opening stock saved." : "Stock added.");
    } catch (error) {
      if (operation && operationRejected(error)) {
        finishOperation(key, operation.id);
        setRetry(null);
      } else if (operation) {
        setRetry(operation);
      }
      setState({ error });
    } finally {
      busy.current = false;
    }
  }

  return (
    <form className="filter-row" onSubmit={submit}>
      <label>{initialize ? "Opening quantity" : "Quantity to add"}
        <input name="quantity" type="number" key={retry?.id ?? "fresh"}
          readOnly={Boolean(retry)} defaultValue={retry?.signature ?? ""} disabled={state.pending} min={minimum} max={MAX_QUANTITY} step="1" required />
      </label>
      <button className="button" disabled={state.pending}>
        {state.pending ? "Saving…" : initialize ? "Initialize stock" : retry ? "Retry restock" : "Restock"}
      </button>
      {retry && <>
        <p>A restock is unconfirmed. Retry the same request or check the history before starting another.</p>
        <button type="button" disabled={state.pending} className="button secondary" onClick={() => {
          finishOperation(key, retry.id);
          setRetry(null);
          setState({});
        }}>I checked the history</button>
      </>}
      <Feedback error={state.error} />
    </form>
  );
}

function StockDetail({ product, onUpdate, notice }) {
  const movements = useResource(`inventory/${product.id}/movements/`, read);
  function update(updated, message) {
    onUpdate(updated, message);
    movements.refresh();
  }

  return (
    <section className="panel stack" aria-labelledby="stock-detail">
      <div className="section-head"><h2 id="stock-detail">{product.name}</h2><StockBadge product={product} /></div>
      {product.stock_tracking_started_at ? <p>Tracking since {timestamp(product.stock_tracking_started_at)}</p>
        : <p>Set an opening quantity to start tracking stock.</p>}
      <StockAction key={product.stock_tracking_started_at ?? "opening"} product={product} onUpdate={update} />
      <Feedback>{notice}</Feedback>
      <h3>Movement history</h3>
      <Feedback loading={movements.loading} error={movements.error} retry={movements.refresh} />
      {movements.data?.length === 0 && <Feedback>No stock movements yet.</Feedback>}
      {movements.data?.length > 0 && (
        <div className="table-scroll">
          <table aria-label="Stock movements">
            <thead><tr><th>Date (Nepal)</th><th>Movement</th><th>Quantity change</th></tr></thead>
            <tbody>{movements.data.map((entry) => (
              <tr key={entry.id}>
                <td>{timestamp(entry.created_at)}</td>
                <td>{movementLabels[entry.movement_type]}{entry.reason && <div>{entry.reason}</div>}{entry.supplier_invoice && <Link className="text-link" to={`/invoices?id=${entry.supplier_invoice}`}>Supplier invoice #{entry.supplier_invoice}</Link>}</td>
                <td>{entry.quantity_change > 0 ? "+" : ""}{quantity(entry.quantity_change)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ShopInventory({ shop }) {
  const inventory = useResource(`inventory/?shop=${shop.id}`, read);
  const [selection, setSelection] = useState(null);
  const list = inventory.data?.filter((product) => product.shop === shop.id);
  const product = selection && list?.find(({ id }) => id === selection.id);

  return (
    <>
      {list && <StockOverview products={list} shopName={shop.name} />}
      <section className="panel stack">
        <div className="section-head"><h2>Stock in {shop.name}</h2><p>Low stock means {LOW_STOCK} units or fewer.</p></div>
        <Feedback loading={inventory.loading} error={inventory.error} retry={inventory.refresh} />
        {list?.length === 0 && <p>No products to track. <Link className="text-link" to="/catalog">Add a product</Link></p>}
        {list?.length > 0 && (
          <div className="table-scroll">
            <table aria-label="Current stock">
              <thead><tr><th>Product</th><th>Quantity</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>{list.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">{row.name}</th><td>{row.stock_quantity === null ? "—" : quantity(row.stock_quantity)}</td>
                    <td><StockBadge product={row} /></td>
                    <td><button className="button secondary" type="button" aria-label={`Manage stock for ${row.name}`}
                      onClick={() => setSelection({ id: row.id })}>Manage</button></td>
                  </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
      {product && <StockDetail key={product.id} product={product} notice={selection.notice}
        onUpdate={(updated, notice) => { setSelection({ id: updated.id, notice }); inventory.refresh(); }} />}
    </>
  );
}

export default function Inventory() {
  const { shop } = useOutletContext();
  return (
    <div className="stack page">
      <h1>Inventory</h1>
      {shop ? <ShopInventory key={shop.id} shop={shop} />
        : <p><Link className="text-link" to="/settings">Create a shop</Link> to start tracking inventory.</p>}
    </div>
  );
}
