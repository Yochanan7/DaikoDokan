import { useEffect, useRef, useState } from "react";
import { CircleCheck } from "lucide-react";
import BarcodeCamera from "./BarcodeCamera";
import { Feedback } from "./Feedback";
import MobileScannerConnection from "./MobileScannerConnection";
import { write } from "../services/business";

const CAPTURED = "Barcode captured successfully";

export default function ProductForm({ shop, product, products = [], initialBarcode = "", onSave, onCancel }) {
  const [state, setState] = useState({});
  const [barcode, setBarcode] = useState(product?.barcode ?? initialBarcode);
  const [capture, setCapture] = useState(initialBarcode ? { id: "initial" } : null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const submitting = useRef(false);
  const name = useRef(null);

  useEffect(() => {
    if (initialBarcode) name.current?.focus();
  }, [initialBarcode]);

  function captureBarcode(raw, feedback) {
    const code = raw.trim();
    if (!code || Array.from(code).length > 64 || code.includes("\u0000")) {
      setCapture(null);
      setState({ error: "This barcode is not supported. Scan another barcode." });
      return;
    }
    setBarcode(code);
    setCapture(feedback);
    setState({});
  }

  function receiveMobileScans(events) {
    if (cameraOpen || submitting.current) return false;
    // One form field can hold one barcode. Use the most recent scan in a batch.
    const event = events.at(-1);
    const duplicate = event.product && event.product.id !== product?.id;
    captureBarcode(event.barcode, {
      id: event.id,
      warning: duplicate ? `This barcode is already registered to ${event.product.name} in this shop.` : null,
    });
    return true;
  }

  function changeBarcode(value) {
    setBarcode(value);
    setCapture(null);
    setState({});
  }

  async function submit(event) {
    event.preventDefault();
    if (cameraOpen || submitting.current) return;
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    const code = fields.barcode.trim();
    delete fields.barcode;
    if (fields.opening_quantity === "") delete fields.opening_quantity;
    else if (!product) fields.opening_quantity = Number(fields.opening_quantity);
    if (code !== (product?.barcode ?? "")) fields.barcode = code || null;
    submitting.current = true;
    setState({ pending: true });
    try {
      const saved = product
        ? await write(`products/${product.id}/`, fields, "PATCH")
        : await write("products/", { ...fields, shop: shop.id });
      if (!product) {
        form.reset();
        setBarcode("");
        setCapture(null);
      }
      setState({});
      onSave(saved);
    } catch (error) {
      setCapture(null);
      setState({ error });
    } finally {
      submitting.current = false;
    }
  }

  return (
    <section className="panel stack">
      <h2>{product ? `Edit ${product.name}` : "Add a product"}</h2>
      <Feedback error={state.error} />
      <form className="stack" onSubmit={submit}>
        <div className="filter-row">
          <label>Product name<input ref={name} name="name" defaultValue={product?.name} maxLength={150} required /></label>
          <label>Price (NPR)<input name="price" type="number" min="0" max="99999999.99"
            step="0.01" defaultValue={product?.price} required /></label>
        </div>
        <div className="filter-row">
          <label>Menu category (optional)
            <input name="menu_category" maxLength={60} defaultValue={product?.menu_category}
              placeholder="e.g. Hot drinks" list="menu-categories" />
            <datalist id="menu-categories">
              {[...new Set(products.map((item) => item.menu_category).filter(Boolean))]
                .map((name) => <option key={name} value={name} />)}
            </datalist>
          </label>
          {!product && <label>Opening quantity (optional)
            <input name="opening_quantity" type="number" step="1" min="0" max="2147483647" />
          </label>}
        </div>
        <p>Set a category to show this item in Quick sales. Clear it to remove the menu shortcut.</p>
        <div className="stack">
          <label>Product barcode (optional)
            <input name="barcode" value={barcode} maxLength={64} autoComplete="off" disabled={state.pending}
              onChange={(event) => changeBarcode(event.target.value)} />
          </label>
          <BarcodeCamera onScan={(raw) => captureBarcode(raw, { id: "camera" })} active={cameraOpen}
            onActiveChange={setCameraOpen} disabled={state.pending} />
          <div className="mobile-scan-notices" role="status">
            {capture && (capture.warning ? (
              <p className="mobile-scan-notice" data-tone="warning">{capture.warning}</p>
            ) : (
              <p className="mobile-scan-notice" data-tone="success" key={capture.id}>
                <CircleCheck className="mobile-scan-check" size={20} aria-hidden="true" />{CAPTURED}
              </p>
            ))}
          </div>
          {barcode && <button className="button secondary self-start" type="button" disabled={cameraOpen || state.pending}
            onClick={() => changeBarcode("")}>Remove barcode</button>}
        </div>
        <div className="filter-row">
          <button className="button" disabled={state.pending || cameraOpen}>{state.pending ? "Saving…" : product ? "Save product" : "Add product"}</button>
          {onCancel && <button className="button secondary" type="button" onClick={onCancel} disabled={state.pending}>Cancel</button>}
        </div>
      </form>
      {!initialBarcode && <MobileScannerConnection shop={shop} onEvents={receiveMobileScans} />}
    </section>
  );
}
