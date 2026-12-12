import { useEffect, useRef, useState } from "react";
import { CircleCheck, Plus, Trash2, TriangleAlert } from "lucide-react";
import { Feedback } from "../components/Feedback";
import BarcodeCamera from "../components/BarcodeCamera";
import MobileScannerConnection from "../components/MobileScannerConnection";
import ProductForm from "../components/ProductForm";
import { MAX_QUANTITY, addScannedProduct, money, read, saleItems, saleTotal, withFilters, write } from "../services/business";
import { checkoutAttempt, finishCheckout } from "../services/receipts";
import { applyMobileScans } from "../services/scanner";

export default function SaleForm({ shop, products, onRecord, retail = false }) {
  const nextLine = useRef(1);
  const submitting = useRef(false);
  const [manualBarcode, setManualBarcode] = useState("");
  const checkout = useRef(null);

  const [lines, setLines] = useState([{ id: 0, product: "", quantity: "1" }]);
  const [state, setState] = useState({});
  const [scanState, setScanState] = useState({});
  const [registrationBarcode, setRegistrationBarcode] = useState(null);
  const [mobileNotices, setMobileNotices] = useState([]);
  const [scannedProducts, setScannedProducts] = useState([]);
  const [cameraOpen, setCameraOpen] = useState(false);
  const scanRequest = useRef(null);
  const availableProducts = Array.from(new Map(
    [...products, ...scannedProducts].map((product) => [product.id, product]),
  ).values());
  const scanBusy = state.pending || scanState.pending || cameraOpen;
  const cartBusy = scanBusy || !availableProducts.length;
  const lastMobileSuccess = mobileNotices.findLast((notice) => notice.tone === "success");

  useEffect(() => () => { scanRequest.current?.abort(); scanRequest.current = null; }, [shop.id]);

  function receiveMobileScans(events) {
    if (scanRequest.current || submitting.current || cameraOpen) return false;
    const results = applyMobileScans(lines, events, nextLine.current);
    nextLine.current = results.nextLine;
    setLines(results.lines);
    if (results.products.size) {
      setScannedProducts((previous) => [
        ...previous.filter(({ id }) => !results.products.has(id)),
        ...results.products.values(),
      ]);
    }
    setMobileNotices(results.notices.slice(-4));
    return true;
  }

  async function scan(raw) {
    const code = raw.trim();
    if (scanRequest.current || submitting.current || state.pending) return;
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
      if (error.status === 404) setScanState({ unknownBarcode: code, error: "Barcode not registered in this shop." });
      else setScanState({ error: error.status ? error : error.message });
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
    if (scanRequest.current || cameraOpen || submitting.current || state.pending) return;
    let items;
    try {
      items = saleItems(lines, availableProducts);
    } catch (error) {
      setState({ error: error.message });
      return;
    }

    submitting.current = true;
    setState({ pending: true });
    try {
      checkout.current = checkoutAttempt(shop.id, items, checkout.current);
      const saved = await write("sales/", { shop: shop.id, items, checkout_id: checkout.current.id });
      finishCheckout(shop.id, checkout.current.id);
      checkout.current = null;
      setLines([{ id: nextLine.current++, product: "", quantity: "1" }]);
      setState({});
      setScanState({});
      setMobileNotices([]);
      onRecord(saved);
    } catch (error) {
      setState({ error });
    } finally {
      submitting.current = false;
    }
  }

  function changeQuantity(line, amount) {
    const value = Number(line.quantity) + amount;
    if (Number.isInteger(value) && value >= 1 && value <= MAX_QUANTITY) {
      update(line.id, "quantity", String(value));
    }
  }

  function registerProduct(barcode) {
    if (!scanRequest.current && !submitting.current && !cameraOpen) setRegistrationBarcode(barcode);
  }

  if (registrationBarcode !== null) {
    // Unmount the sales connection while the product form owns its own pairing.
    return <ProductForm shop={shop} initialBarcode={registrationBarcode}
      onCancel={() => setRegistrationBarcode(null)}
      onSave={(product) => {
        setScannedProducts((previous) => [...previous.filter(({ id }) => id !== product.id), product]);
        setMobileNotices((previous) => previous.filter(({ barcode }) => barcode !== registrationBarcode));
        setScanState({ notice: "Product registered. Scan it again or select it to add it to the sale." });
        setRegistrationBarcode(null);
      }} />;
  }

  return (
    <section className={retail ? "record-grid" : "panel stack"}>
      <div className={retail ? "panel stack record-picker" : "stack"}>
      <h2>{retail ? "Barcode scanner" : "Record a sale"}</h2>
      <Feedback error={state.error} />
      <div className="stack">
        <BarcodeCamera onScan={scan} active={cameraOpen} onActiveChange={setCameraOpen}
          disabled={scanState.pending || state.pending} />
        <Feedback loading={scanState.pending} error={scanState.error}>{scanState.notice}</Feedback>
        {retail && scanState.unknownBarcode && (
          <button type="button" className="button secondary self-start" disabled={scanBusy}
            onClick={() => registerProduct(scanState.unknownBarcode)}>Register product</button>
        )}
        <MobileScannerConnection shop={shop} onEvents={receiveMobileScans} />
        <div className="stack mobile-scan-notices" role="status" aria-live="polite">
          {mobileNotices.map(({ id, tone, text, barcode }) => (
            <div className="stack" key={id}>
              <p className="mobile-scan-notice" data-tone={tone}>
                {tone === "success"
                  ? <CircleCheck className="mobile-scan-check" size={20} aria-hidden="true" />
                  : <TriangleAlert size={20} aria-hidden="true" />}
                {text}
              </p>
              {retail && barcode && (
                <button type="button" className="button secondary self-start" disabled={scanBusy}
                  onClick={() => registerProduct(barcode)}>Register product</button>
              )}
            </div>
          ))}
        </div>
      </div>
      {retail && (
        <>
          <form className="stack" onSubmit={(event) => {
            event.preventDefault();
            if (scanBusy) return;
            scan(manualBarcode);
            setManualBarcode("");
          }}>
            <label>Enter barcode
              <input
                value={manualBarcode}
                onChange={(event) => setManualBarcode(event.target.value)}
                placeholder="Enter product barcode"
                maxLength={64}
              />
            </label>
            <button className="button secondary"
              disabled={scanBusy || !manualBarcode.trim()}>
              Find barcode
            </button>
          </form>
        </>
      )}
      </div>
      <form className={retail ? "panel stack record-cart" : "stack"} onSubmit={submit}>
        {retail && <h2>Current transaction</h2>}
        <fieldset className="stack sale-lines" disabled={cartBusy}>
          <legend className="sr-only">Sale items</legend>
          {lines.map((line, index) => {
            const mobileScan = mobileNotices.findLast((notice) => notice.lineId === line.id);
            return (
            <div className="sale-line mobile-scan-row" key={line.id}>
              {mobileScan && <span key={mobileScan.id} className="mobile-scan-row-flash" aria-hidden="true" />}
              <label>{`Product ${index + 1}`}<select required value={line.product}
                onChange={(event) => update(line.id, "product", event.target.value)}>
                <option value="">Choose a product</option>
                {availableProducts.map((product) => (
                  <option key={product.id} value={product.id}>{product.name} · {money(product.price)}</option>
                ))}
              </select></label>
              <label>{`Quantity ${index + 1}`}<input className={mobileScan ? "mobile-scan-quantity-input" : undefined}
                type="number" min="1" max={MAX_QUANTITY} step="1" required value={line.quantity}
                onChange={(event) => update(line.id, "quantity", event.target.value)} />
                {mobileScan && <span key={mobileScan.id} className="mobile-scan-quantity-flash" aria-hidden="true" />}
              </label>
              {retail && (
                <div className="record-quantity">
                  <button type="button" className="button secondary"
                    aria-label="Decrease quantity"
                    disabled={Number(line.quantity) <= 1}
                    onClick={() => changeQuantity(line, -1)}>−</button>
                  <button type="button" className="button secondary"
                    aria-label="Increase quantity"
                    disabled={Number(line.quantity) >= MAX_QUANTITY}
                    onClick={() => changeQuantity(line, 1)}>+</button>
                </div>
              )}
              {(retail || lines.length > 1) && <button className="button secondary" type="button" aria-label={`Remove item ${index + 1}`}
                onClick={() => {
                   const remaining = lines.filter(({ id }) => id !== line.id);
                   setLines(remaining.length ? remaining : [
                     { id: nextLine.current++, product: "", quantity: "1" }
                   ]);
                 }}><Trash2 size={17} aria-hidden="true" /></button>}
            </div>
            );
          })}
          {lines.length < 100 && <button type="button" className="button secondary self-start"
            onClick={() => {
              const id = nextLine.current++;
              setLines((previous) => [...previous, { id, product: "", quantity: "1" }]);
            }}><Plus size={17} aria-hidden="true" />Add another product</button>}
        </fieldset>
        <div className="section-head">
          <p>{retail ? "Total" : "Estimated total"} <strong key={lastMobileSuccess?.id}
            className={lastMobileSuccess ? "mobile-scan-total" : undefined}>{estimate === null ? "—" : money(estimate)}</strong></p>
          <button className="button" disabled={cartBusy || (retail && estimate === null)}>
            {state.pending ? "Recording…" : retail ? "Confirm sale" : "Record sale"}
          </button>
        </div>
        {retail && (
          <button type="button" className="button secondary"
            disabled={cartBusy}
            onClick={() => {
              setLines([{ id: nextLine.current++, product: "", quantity: "1" }]);
              setScanState({});
              setMobileNotices([]);
              setState({});
            }}>
            Clear transaction
          </button>
        )}
      </form>
    </section>
  );
}
