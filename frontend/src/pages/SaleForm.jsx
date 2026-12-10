import { useEffect, useRef, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Feedback } from "../components/Feedback";
import BarcodeCamera from "../components/BarcodeCamera";
import { MAX_QUANTITY, addScannedProduct, money, read, saleItems, saleTotal, withFilters, write } from "../services/business";

export default function SaleForm({ shop, products, onRecord }) {
  const nextLine = useRef(1);
  const [lines, setLines] = useState([{ id: 0, product: "", quantity: "1" }]);
  const [state, setState] = useState({});
  const [scanState, setScanState] = useState({});
  const [scannedProducts, setScannedProducts] = useState([]);
  const [cameraOpen, setCameraOpen] = useState(false);
  const scanRequest = useRef(null);
  const availableProducts = Array.from(new Map(
    [...products, ...scannedProducts].map((product) => [product.id, product]),
  ).values());
  const cartBusy = state.pending || scanState.pending || cameraOpen || !availableProducts.length;

  useEffect(() => () => { scanRequest.current?.abort(); scanRequest.current = null; }, [shop.id]);

  async function scan(raw) {
    const code = raw.trim();
    if (scanRequest.current || state.pending) return;
    if (!code || code.length > 64) {
      setScanState({ error: "Unsupported barcode. Scan another product." });
      return;
    }
    const controller = new AbortController();
    scanRequest.current = controller;
    setScanState({ pending: true });
    try {
      const product = await read(withFilters("products/barcode/", { shop: shop.id, barcode: code }), controller.signal);
      if (controller.signal.aborted) return;
      // Cart editing is disabled during lookup, so this draft cannot change underneath it.
      setLines(addScannedProduct(lines, product, nextLine.current++));
      setScannedProducts((previous) => [...previous.filter(({ id }) => id !== product.id), product]);
      setScanState({ notice: `${product.name} added.` });
    } catch (error) {
      if (controller.signal.aborted) return;
      setScanState({ error: error.status === 404 ? "Barcode not registered in this shop." : error.status ? error : error.message });
    } finally {
      if (scanRequest.current === controller) {
        scanRequest.current = null;
      }
    }
  }
  let estimate = null;
  try {
    estimate = saleTotal(saleItems(lines, availableProducts).map((line) => ({
      ...line, unit_price: availableProducts.find(({ id }) => id === line.product).price,
    })));
  } catch {
    // An incomplete line has no estimated total yet.
  }

  function update(id, field, value) {
    setLines((previous) => previous.map((line) => line.id === id ? { ...line, [field]: value } : line));
  }

  async function submit(event) {
    event.preventDefault();
    if (scanRequest.current || cameraOpen || state.pending) return;
    let items;
    try {
      items = saleItems(lines, availableProducts);
    } catch (error) {
      setState({ error: error.message });
      return;
    }

    setState({ pending: true });
    try {
      const saved = await write("sales/", { shop: shop.id, items });
      setLines([{ id: nextLine.current++, product: "", quantity: "1" }]);
      setState({});
      setScanState({});
      onRecord(`Sale #${saved.id} recorded.`);
    } catch (error) {
      setState({ error });
    }
  }

  return (
    <section className="panel stack">
      <h2>Record a sale</h2>
      <Feedback error={state.error} />
      <div className="stack">
        <BarcodeCamera onScan={scan} active={cameraOpen} onActiveChange={setCameraOpen}
          disabled={scanState.pending || state.pending} />
        <Feedback loading={scanState.pending} error={scanState.error}>{scanState.notice}</Feedback>
      </div>
      <form className="stack" onSubmit={submit}>
        <fieldset className="stack sale-lines" disabled={cartBusy}>
          <legend className="sr-only">Sale items</legend>
          {lines.map((line, index) => (
            <div className="sale-line" key={line.id}>
              <label>{`Product ${index + 1}`}<select required value={line.product}
                onChange={(event) => update(line.id, "product", event.target.value)}>
                <option value="">Choose a product</option>
                {availableProducts.map((product) => (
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
          <button className="button" disabled={cartBusy}>{state.pending ? "Recording…" : "Record sale"}</button>
        </div>
      </form>
    </section>
  );
}
