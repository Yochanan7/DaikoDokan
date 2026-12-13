import TransactionProductSelect from "../components/TransactionProductSelect";
// ==========================================
// 1. Imports and Dependencies
// ==========================================

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CircleCheck, Plus, Trash2, TriangleAlert } from "lucide-react";

import { Feedback } from "../components/Feedback";
import BarcodeCamera from "../components/BarcodeCamera";
import MobileScannerConnection from "../components/MobileScannerConnection";
import QuickSales from "../components/QuickSales";
import ProductForm from "../components/ProductForm";

import {
  MAX_QUANTITY,
  addScannedProduct,
  money,
  read,
  saleItems,
  saleTotal,
  withFilters,
  write,
} from "../services/business";
import { operationRejected, pendingOperation } from "../services/operations";
import {
  checkoutAttempt,
  finishCheckout,
  sameCheckout,
} from "../services/receipts";
import { applyMobileScans } from "../services/scanner";

export default function SaleForm({ shop, products, onRecord, retail = false }) {
  // ==========================================
  // 2. State Management
  // ==========================================

  // #region Transaction and scanner state
  const nextLine = useRef(1);
  const submitting = useRef(false);
  const [manualBarcode, setManualBarcode] = useState("");

  // A refresh can interrupt checkout after the server has recorded the sale.
  const [unconfirmed, setUnconfirmed] = useState(() =>
    pendingOperation(`daiko-checkout:${shop.id}`),
  );
  const checkout = useRef(unconfirmed);

  const [lines, setLines] = useState([{ id: 0, product: "", quantity: "1" }]);
  const [state, setState] = useState({});
  const [scanState, setScanState] = useState({});
  const [registrationBarcode, setRegistrationBarcode] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [mobileNotices, setMobileNotices] = useState([]);
  const [scannedProducts, setScannedProducts] = useState([]);
  const [cameraOpen, setCameraOpen] = useState(false);
  // #endregion

  // ==========================================
  // 3. References and Derived Data
  // ==========================================

  const scanRequest = useRef(null);

  // Prefer the latest scan when the same product also appears in the catalog.
  const availableProducts = Array.from(
    new Map(
      [...(catalog ?? products), ...scannedProducts].map((product) => [
        product.id,
        product,
      ]),
    ).values(),
  );

  const scanBusy = state.pending || scanState.pending || cameraOpen;
  const cartBusy = scanBusy || !availableProducts.length;
  const lastMobileSuccess = mobileNotices.findLast(
    (notice) => notice.tone === "success",
  );

  // ==========================================
  // 4. Barcode Scanning
  // ==========================================

  // Cancel the lookup started by scan() if the cashier leaves or switches shops.
  useEffect(
    () => () => {
      scanRequest.current?.abort();
      scanRequest.current = null;
    },
    [shop.id],
  );

  // ==========================================
  // 5. Mobile Scanner Communication
  // ==========================================

  // #region Incoming scan batches and feedback
  function receiveMobileScans(events) {
    // Returning false keeps the web scanner on this batch until the cart is ready.
    if (
      scanRequest.current ||
      submitting.current ||
      cameraOpen ||
      registrationBarcode !== null
    )
      return false;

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
      const warnings = new Map(
        [...previous, ...results.notices]
          .filter((notice) => notice.tone === "warning")
          .map((notice) => [notice.barcode ?? notice.id, notice]),
      );
      return [
        ...warnings.values(),
        ...results.notices
          .filter((notice) => notice.tone === "success")
          .slice(-4),
      ];
    });

    return true;
  }
  // #endregion

  // ==========================================
  // 6. Cart Management
  // ==========================================

  // #region Adding products by menu selection or barcode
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

    // Enforce barcode limits and keep pairing links out of product lookups.
    if (
      !code ||
      Array.from(code).length > 64 ||
      code.includes("\u0000") ||
      code.includes("#scanner=")
    ) {
      setScanState({ error: "Unsupported barcode. Scan another product." });
      return;
    }

    const controller = new AbortController();
    scanRequest.current = controller;
    setScanState({ pending: true });

    try {
      const product = await read(
        withFilters("products/barcode/", { shop: shop.id, barcode: code }),
        controller.signal,
      );
      if (controller.signal.aborted) return;

      setScannedProducts((previous) => [
        ...previous.filter(({ id }) => id !== product.id),
        product,
      ]);
      addProduct(product);
    } catch (error) {
      if (controller.signal.aborted) return;

      // Offer registration only when the shop has no matching product.
      if (error.status === 404)
        setScanState({
          unknownBarcode: code,
          error: "Barcode not registered in this shop.",
        });
      else setScanState({ error: error.status ? error : error.message });
    } finally {
      if (scanRequest.current === controller) {
        scanRequest.current = null;
      }
    }
  }
  // #endregion

  // ==========================================
  // 7. Price Calculation
  // ==========================================

  let estimate = null;

  try {
    estimate = saleTotal(
      saleItems(lines, availableProducts).map((line) => ({
        ...line,
        unit_price: availableProducts.find(({ id }) => id === line.product)
          .price,
      })),
    );
  } catch {
    // An incomplete line has no estimated total yet.
  }

  // Display selected items even when a newly added row is still empty.
  // Checkout continues to require every row to pass saleItems validation.
  function pricedItems(draft) {
    return saleItems(draft, availableProducts).map((item) => ({
      ...item,
      unit_price: availableProducts.find(({ id }) => id === item.product).price,
    }));
  }

  let previewTotal = null;
  let previewCount = null;
  if (retail) {
    const selected = lines.filter((line) => line.product);
    if (!selected.length) {
      previewTotal = "0.00";
      previewCount = 0;
    } else {
      try {
        const items = pricedItems(selected);
        previewTotal = saleTotal(items);
        previewCount = items.reduce((sum, item) => sum + item.quantity, 0);
      } catch {
        // Invalid quantities or duplicate products must be corrected first.
      }
    }
  }

  function lineAmount(line) {
    try {
      return money(saleTotal(pricedItems([line])));
    } catch {
      return "—";
    }
  }

  // Edit by line ID so removing a row does not shift the target of an edit.
  function update(id, field, value) {
    setLines((previous) =>
      previous.map((line) =>
        line.id === id ? { ...line, [field]: value } : line,
      ),
    );
  }

  // ==========================================
  // 8. Checkout and Sale Submission
  // ==========================================

  // #region Validation, confirmation and recovery
  async function submit(event) {
    event.preventDefault();

    // The ref blocks a second click even before React disables the button.
    if (
      scanRequest.current ||
      cameraOpen ||
      submitting.current ||
      state.pending
    )
      return;

    let items;

    try {
      // Let the server catch price changes before it records the sale.
      items = saleItems(lines, availableProducts).map((line) => ({
        ...line,
        expected_unit_price: availableProducts.find(
          ({ id }) => id === line.product,
        ).price,
      }));
    } catch (error) {
      setState({ error: error.message });
      return;
    }

    // Resolve the previous sale before submitting a different cart.
    if (unconfirmed && !sameCheckout(unconfirmed, items)) {
      setState({
        error:
          "Check the earlier sale in Receipts and clear the transaction before changing the order.",
      });
      return;
    }

    submitting.current = true;
    setState({ pending: true });

    try {
      // Reuse the checkout ID on retry so the server deducts stock only once.
      checkout.current = checkoutAttempt(shop.id, items, checkout.current);
      const saved = await write("sales/", {
        shop: shop.id,
        items,
        checkout_id: checkout.current.id,
      });

      // Keep the cart until the server confirms a sale for the active shop.
      if (!saved?.id || saved.shop !== shop.id)
        throw new Error("Missing checkout confirmation.");

      finishCheckout(shop.id, checkout.current.id);
      checkout.current = null;
      setUnconfirmed(null);
      setLines([{ id: nextLine.current++, product: "", quantity: "1" }]);
      setState({});
      setScanState({});
      setMobileNotices([]);
      onRecord(saved);
    } catch (error) {
      // A lost response can hide a successful sale. Keep its ID for retries.
      if (checkout.current && operationRejected(error)) {
        finishCheckout(shop.id, checkout.current.id);
        checkout.current = null;
        setUnconfirmed(null);
      } else {
        setUnconfirmed(checkout.current);
      }

      // Let the cashier review the updated total before confirming again.
      if (error.data?.code === "price_changed") {
        try {
          const latest = await read(`products/?shop=${shop.id}`);
          setCatalog(latest.filter((product) => product.shop === shop.id));
          setScannedProducts([]);
        } catch {
          setState({
            error:
              "Prices changed. Could not reload the catalog. Check connectivity and retry.",
          });
          return;
        }
      }

      setState({ error });
    } finally {
      submitting.current = false;
    }
  }
  // #endregion

  // Use the same quantity limits for the step buttons and the numeric input.
  function changeQuantity(line, amount) {
    const value = Number(line.quantity) + amount;
    if (Number.isInteger(value) && value >= 1 && value <= MAX_QUANTITY) {
      update(line.id, "quantity", String(value));
    }
  }

  // ==========================================
  // 9. Product Registration
  // ==========================================

  function registerProduct(barcode) {
    if (!scanRequest.current && !submitting.current && !cameraOpen)
      setRegistrationBarcode(barcode);
  }

  // ==========================================
  // 10. User Interface
  // ==========================================

  // #region Product entry and checkout controls
  return (
    <>
      {/* 10.1 — Empty Product State */}
      {!availableProducts.length && registrationBarcode === null && (
        <section className="panel stack">
          <h2>No products yet</h2>
          <p>
            Scan a barcode to register your first product or{" "}
            <Link className="text-link" to="/catalog">
              add products
            </Link>
            .
          </p>
        </section>
      )}

      {/* 10.2 — Product Registration */}
      {registrationBarcode !== null && (
        <ProductForm
          shop={shop}
          products={availableProducts}
          initialBarcode={registrationBarcode}
          onCancel={() => setRegistrationBarcode(null)}
          onSave={(product) => {
            setScannedProducts((previous) => [
              ...previous.filter(({ id }) => id !== product.id),
              product,
            ]);
            setMobileNotices((previous) =>
              previous.filter(({ barcode }) => barcode !== registrationBarcode),
            );
            setScanState({
              notice:
                "Product registered. Scan it again or select it to add it to the sale.",
            });
            setRegistrationBarcode(null);
          }}
        />
      )}

      {/* Keep the scanner paired while the cashier registers an unknown barcode. */}
      <section
        hidden={registrationBarcode !== null}
        className={retail ? "record-grid" : "panel stack"}
      >
        <div className="stack record-tools">
          {/* 10.3 — Quick Sales */}
          {retail && (
            <QuickSales
              products={availableProducts}
              onAdd={addProduct}
              disabled={cartBusy}
            />
          )}

          {/* 10.4 — Barcode Scanner */}
          <div className={retail ? "panel stack record-picker" : "stack"}>
            <h2>{retail ? "Barcode scanner" : "Record a sale"}</h2>
            <Feedback error={state.error} />
            {unconfirmed && (
              <p role="alert">
                A sale is unconfirmed. Retry the same items or check Receipts
                and clear the transaction before starting a new sale.
              </p>
            )}
            <div className="stack">
              <BarcodeCamera
                onScan={scan}
                active={cameraOpen}
                onActiveChange={setCameraOpen}
                disabled={scanState.pending || state.pending}
              />
              <Feedback loading={scanState.pending} error={scanState.error}>
                {scanState.notice}
              </Feedback>
              {retail && scanState.unknownBarcode && (
                <button
                  type="button"
                  className="button secondary self-start"
                  disabled={scanBusy}
                  onClick={() => registerProduct(scanState.unknownBarcode)}
                >
                  Register product
                </button>
              )}

              {/* 10.5 — Mobile Scanner Connection */}
              <MobileScannerConnection
                shop={shop}
                onEvents={receiveMobileScans}
              />
              <div
                className="stack mobile-scan-notices"
                role="status"
                aria-live="polite"
              >
                {mobileNotices.map(({ id, tone, text, barcode }) => (
                  <div className="stack" key={id}>
                    <p className="mobile-scan-notice" data-tone={tone}>
                      {tone === "success" ? (
                        <CircleCheck
                          className="mobile-scan-check"
                          size={20}
                          aria-hidden="true"
                        />
                      ) : (
                        <TriangleAlert size={20} aria-hidden="true" />
                      )}
                      {text}
                    </p>
                    {tone === "warning" && (
                      <button
                        type="button"
                        className="text-link dismiss-scan"
                        onClick={() =>
                          setMobileNotices((notices) =>
                            notices.filter((item) => item.id !== id),
                          )
                        }
                      >
                        Dismiss
                      </button>
                    )}
                    {retail && barcode && (
                      <button
                        type="button"
                        className="button secondary self-start"
                        disabled={scanBusy}
                        onClick={() => registerProduct(barcode)}
                      >
                        Register product
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            {/* 10.6 — Manual Barcode Entry */}
            {retail && (
              <form
                className="stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (scanBusy) return;
                  scan(manualBarcode);
                  setManualBarcode("");
                }}
              >
                <label>
                  Enter barcode
                  <input
                    value={manualBarcode}
                    onChange={(event) => setManualBarcode(event.target.value)}
                    placeholder="Enter product barcode"
                    maxLength={64}
                  />
                </label>
                <button
                  className="button secondary"
                  disabled={scanBusy || !manualBarcode.trim()}
                >
                  Find barcode
                </button>
              </form>
            )}
          </div>
        </div>

        {/* 10.7 — Shopping Cart */}
        <form
          className={retail ? "panel stack record-cart transaction-cart" : "stack"}
          onSubmit={submit}
        >
          {retail && (
            <header className="transaction-header">
              <h2>Current transaction</h2>
              <button
                type="button"
                className="transaction-clear"
                disabled={cartBusy}
                onClick={() => {
                  if (checkout.current) {
                    if (
                      !window.confirm(
                        "Check receipt history first. Start a new transaction and stop retrying the previous checkout?",
                      )
                    )
                      return;
                    finishCheckout(shop.id, checkout.current.id);
                    checkout.current = null;
                    setUnconfirmed(null);
                  }
                  setLines([
                    { id: nextLine.current++, product: "", quantity: "1" },
                  ]);
                  setScanState({});
                  setMobileNotices([]);
                  setState({});
                }}
              >
                Clear transaction
              </button>
            </header>
          )}
          <fieldset className="stack sale-lines" disabled={cartBusy}>
            <legend className="sr-only">Sale items</legend>
            {retail && (
              <div className="transaction-columns" aria-hidden="true">
                <span>Product</span>
                <span>Quantity</span>
                <span>Amount</span>
                <span />
              </div>
            )}
            {lines.map((line, index) => {
              const mobileScan = mobileNotices.findLast(
                (notice) => notice.lineId === line.id,
              );
              return (
                <div className="sale-line mobile-scan-row" key={line.id}>
                  {mobileScan && (
                    <span
                      key={mobileScan.id}
                      className="mobile-scan-row-flash"
                      aria-hidden="true"
                    />
                  )}
                  <label className={retail ? "transaction-product" : undefined}>
                    <span className={retail ? "sr-only" : undefined}>
                      {`Product ${index + 1}`}
                    </span>
                    {retail ? (
  <TransactionProductSelect
    products={availableProducts}
    value={line.product}
    disabled={cartBusy}
    label={`Product ${index + 1}`}
    onChange={(value) => update(line.id, "product", value)}
  />
) : (
  <select
                      required
                      value={line.product}
                      onChange={(event) =>
                        update(line.id, "product", event.target.value)
                      }
                    >
                      <option value="">Choose a product</option>
                      {availableProducts.map((product) => (
                        <option key={product.id} value={product.id}>
                          {product.name} · {money(product.price)}{retail ? " each" : ""}
                        </option>
                      ))}
                    </select>
)}
                  </label>

                  {/* 10.8 — Quantity Controls */}
                  {retail ? (
                    <div className="transaction-stepper">
                      <button
                        type="button"
                        className="button secondary"
                        aria-label="Decrease quantity"
                        disabled={!line.product || Number(line.quantity) <= 1}
                        onClick={() => changeQuantity(line, -1)}
                      >
                        −
                      </button>
                      <label className="transaction-quantity-label">
                        <span className="sr-only">{`Quantity ${index + 1}`}</span>
                        <input
                          className={
                            mobileScan ? "mobile-scan-quantity-input" : undefined
                          }
                          type="number"
                          min="1"
                          max={MAX_QUANTITY}
                          step="1"
                          required
                          disabled={!line.product}
                          value={line.quantity}
                          onChange={(event) =>
                            update(line.id, "quantity", event.target.value)
                          }
                        />
                        {mobileScan && (
                          <span
                            key={mobileScan.id}
                            className="mobile-scan-quantity-flash"
                            aria-hidden="true"
                          />
                        )}
                      </label>
                      <button
                        type="button"
                        className="button secondary"
                        aria-label="Increase quantity"
                        disabled={!line.product || Number(line.quantity) >= MAX_QUANTITY}
                        onClick={() => changeQuantity(line, 1)}
                      >
                        +
                      </button>
                    </div>
                  ) : (
                    <label>
                      {`Quantity ${index + 1}`}
                      <input
                        className={
                          mobileScan ? "mobile-scan-quantity-input" : undefined
                        }
                        type="number"
                        min="1"
                        max={MAX_QUANTITY}
                        step="1"
                        required
                        value={line.quantity}
                        onChange={(event) =>
                          update(line.id, "quantity", event.target.value)
                        }
                      />
                      {mobileScan && (
                        <span
                          key={mobileScan.id}
                          className="mobile-scan-quantity-flash"
                          aria-hidden="true"
                        />
                      )}
                    </label>
                  )}
                  {retail && (
                    <strong className="transaction-amount">
                      <span className="sr-only">Amount: </span>
                      {lineAmount(line)}
                    </strong>
                  )}

                  {(retail || lines.length > 1) && (
                    <button
                      className={retail ? "button secondary transaction-remove" : "button secondary"}
                      type="button"
                      aria-label={`Remove item ${index + 1}`}
                      onClick={() => {
                        const remaining = lines.filter(
                          ({ id }) => id !== line.id,
                        );
                        setLines(
                          remaining.length
                            ? remaining
                            : [
                                {
                                  id: nextLine.current++,
                                  product: "",
                                  quantity: "1",
                                },
                              ],
                        );
                      }}
                    >
                      <Trash2 size={17} aria-hidden="true" />
                    </button>
                  )}
                </div>
              );
            })}

            {lines.length < 100 && (
              <button
                type="button"
                className={retail ? "button secondary transaction-add" : "button secondary self-start"}
                onClick={() => {
                  const id = nextLine.current++;
                  setLines((previous) => [
                    ...previous,
                    { id, product: "", quantity: "1" },
                  ]);
                }}
              >
                <Plus size={17} aria-hidden="true" />
                Add another product
              </button>
            )}
          </fieldset>

          {/* 10.9 — Total and Checkout */}
          <div className={retail ? "section-head transaction-footer" : "section-head"}>
            <p>
              {retail
                ? `${estimate === null && previewCount !== null && previewCount > 0 ? "Subtotal" : "Total"}${previewCount === null ? "" : ` (${previewCount} ${previewCount === 1 ? "item" : "items"})`}`
                : "Estimated total"}{" "}
              <strong
                key={lastMobileSuccess?.id}
                className={lastMobileSuccess ? "mobile-scan-total" : undefined}
              >
                {(retail ? previewTotal : estimate) === null ? "—" : money(retail ? previewTotal : estimate)}
              </strong>
            </p>
            {retail && estimate === null && lines.some((line) => line.product) && (
              <p className="transaction-hint" role="status">
                Complete or remove unfinished rows and correct any invalid quantities or duplicate products before confirming.
              </p>
            )}
            <button
              className={retail ? "button transaction-confirm" : "button"}
              aria-label={retail ? (state.pending ? "Recording…" : "Confirm sale") : undefined}
              disabled={cartBusy || (retail && estimate === null)}
            >
              {state.pending
                ? "Recording…"
                : retail
                  ? `Confirm sale${estimate === null ? "" : ` · ${money(estimate)}`}`
                  : "Record sale"}
            </button>
          </div>
        </form>
      </section>
    </>
  );
  // #endregion
}
