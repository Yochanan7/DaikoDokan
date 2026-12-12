import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CircleCheck, Plus, Trash2, TriangleAlert } from "lucide-react";
import { Feedback } from "../components/Feedback";
import BarcodeCamera from "../components/BarcodeCamera";
import MobileScannerConnection from "../components/MobileScannerConnection";
import QuickSales from "../components/QuickSales";
import ProductForm from "../components/ProductForm";
import { MAX_QUANTITY, addScannedProduct, money, read, saleItems, saleTotal, withFilters, write } from "../services/business";
import { operationRejected, pendingOperation } from "../services/operations";
import { checkoutAttempt, finishCheckout, sameCheckout } from "../services/receipts";
import { applyMobileScans } from "../services/scanner";

export default function SaleForm({ shop, products, onRecord, retail = false }) {
  const nextLine = useRef(1);
  const submitting = useRef(false);
  const [manualBarcode, setManualBarcode] = useState("");
  const [unconfirmed, setUnconfirmed] = useState(() => pendingOperation(`daiko-checkout:${shop.id}`));
  const checkout = useRef(unconfirmed);

  const [lines, setLines] = useState([{ id: 0, product: "", quantity: "1" }]);
  const [state, setState] = useState({});
  const [scanState, setScanState] = useState({});
  const [registrationBarcode, setRegistrationBarcode] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [mobileNotices, setMobileNotices] = useState([]);
  const [scannedProducts, setScannedProducts] = useState([]);
  const [cameraOpen, setCameraOpen] = useState(false);
  const scanRequest = useRef(null);
  const availableProducts = Array.from(new Map(
    [...(catalog ?? products), ...scannedProducts].map((product) => [product.id, product]),
  ).values());
  const scanBusy = state.pending || scanState.pending || cameraOpen;
  const cartBusy = scanBusy || !availableProducts.length;
  const lastMobileSuccess = mobileNotices.findLast((notice) => notice.tone === "success");

  useEffect(() => () => { scanRequest.current?.abort(); scanRequest.current = null; }, [shop.id]);

  function receiveMobileScans(events) {
    if (scanRequest.current || submitting.current || cameraOpen || registrationBarcode !== null) return false;
    const results = applyMobileScans(lines, events, nextLine.current);
    nextLine.current = results.nextLine;
    setLines(results.lines);
    if (results.products.size) {
      setScannedProducts((previous) => [
        ...previous.filter(({ id }) => !results.products.has(id)),
        ...results.products.values(),
      ]);
    }
    // Backlogged batches may include unknown products that need action.
    setMobileNotices((previous) => {
      const warnings = new Map([...previous, ...results.notices]
        .filter((notice) => notice.tone === "warning")
        .map((notice) => [notice.barcode ?? notice.id, notice]));
      return [...warnings.values(), ...results.notices.filter((notice) => notice.tone === "success").slice(-4)];
    });
    return true;
  }

  function addProduct(product) {
    try {
      setLines(addScannedProduct(lines, product, nextLine.current++));
      setScanState({ notice: `${product.name} added.` });
    } catch (error) {
      setScanState({ error: error.message });
    }
  }

  async function scan(raw) {
    const code = raw.trim();
    if (scanRequest.current || submitting.current || state.pending) return;
    if (!code || Array.from(code).length > 64 || code.includes("\u0000") || code.includes("#scanner=")) {
      setScanState({ error: "Unsupported barcode. Scan another product." });
      return;
    }
    const controller = new AbortController();
    scanRequest.current = controller;
    setScanState({ pending: true });
    try {
      const product = await read(withFilters("products/barcode/", { shop: shop.id, barcode: code }), controller.signal);
      if (controller.signal.aborted) return;
      setScannedProducts((previous) => [...previous.filter(({ id }) => id !== product.id), product]);
      addProduct(product);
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
      items = saleItems(lines, availableProducts).map((line) => ({
        ...line,
        expected_unit_price: availableProducts.find(({ id }) => id === line.product).price,
      }));
    } catch (error) {
      setState({ error: error.message });
      return;
    }

    if (unconfirmed && !sameCheckout(unconfirmed, items)) {
      setState({ error: "Check the earlier sale in Receipts and clear the transaction before changing the order." });
      return;
    }
    submitting.current = true;
    setState({ pending: true });
    try {
      checkout.current = checkoutAttempt(shop.id, items, checkout.current);
      const saved = await write("sales/", { shop: shop.id, items, checkout_id: checkout.current.id });
      if (!saved?.id || saved.shop !== shop.id) throw new Error("Missing checkout confirmation.");
      finishCheckout(shop.id, checkout.current.id);
      checkout.current = null;
      setUnconfirmed(null);
      setLines([{ id: nextLine.current++, product: "", quantity: "1" }]);
      setState({});
      setScanState({});
      setMobileNotices([]);
      onRecord(saved);
    } catch (error) {
      if (checkout.current && operationRejected(error)) {
        finishCheckout(shop.id, checkout.current.id);
        checkout.current = null;
        setUnconfirmed(null);
      } else {
        setUnconfirmed(checkout.current);
      }
      if (error.data?.code === "price_changed") {
        try {
          const latest = await read(`products/?shop=${shop.id}`);
          setCatalog(latest.filter((product) => product.shop === shop.id));
          setScannedProducts([]);
        } catch {
          setState({ error: "Prices changed. Could not reload the catalog. Check connectivity and retry." });
          return;
        }
      }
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

  return (
    <>
      {!availableProducts.length && registrationBarcode === null && (
        <section className="panel stack">
          <h2>No products yet</h2>
          <p>Scan a barcode to register your first product or <Link className="text-link" to="/catalog">add products</Link>.</p>
        </section>
      )}
      {registrationBarcode !== null && <ProductForm shop={shop} products={availableProducts} initialBarcode={registrationBarcode}
        onCancel={() => setRegistrationBarcode(null)}
        onSave={(product) => {
          setScannedProducts((previous) => [...previous.filter(({ id }) => id !== product.id), product]);
          setMobileNotices((previous) => previous.filter(({ barcode }) => barcode !== registrationBarcode));
          setScanState({ notice: "Product registered. Scan it again or select it to add it to the sale." });
          setRegistrationBarcode(null);
        }} />}
      <section hidden={registrationBarcode !== null} className={retail ? "record-grid" : "panel stack"}>
        <div className="stack record-tools">
          {retail && <QuickSales products={availableProducts} onAdd={addProduct} disabled={cartBusy} />}
          <div className={retail ? "panel stack record-picker" : "stack"}>
            <h2>{retail ? "Barcode scanner" : "Record a sale"}</h2>
            <Feedback error={state.error} />
            {unconfirmed && <p role="alert">A sale is unconfirmed. Retry the same items or check Receipts and clear the transaction before starting a new sale.</p>}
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
                    {tone === "warning" && <button type="button" className="text-link dismiss-scan"
                      onClick={() => setMobileNotices((notices) => notices.filter((item) => item.id !== id))}>Dismiss</button>}
                    {retail && barcode && (
                      <button type="button" className="button secondary self-start" disabled={scanBusy}
                        onClick={() => registerProduct(barcode)}>Register product</button>
                    )}
                  </div>
                ))}
              </div>
            </div>
            {retail && (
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
            )}
          </div>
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
                if (checkout.current) {
                  if (!window.confirm("Check receipt history first. Start a new transaction and stop retrying the previous checkout?")) return;
                  finishCheckout(shop.id, checkout.current.id);
                  checkout.current = null;
                  setUnconfirmed(null);
                }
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
    </>
  );
}
