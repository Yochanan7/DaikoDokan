import { useEffect, useRef, useState } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { Feedback } from "../components/Feedback";
import { money, read, timestamp, write } from "../services/business";
import { parseAmount, prepareInvoice } from "../services/invoices";
import { useResource } from "../services/useResource";
import "./invoices.css";

const emptyLine = { name: "", product: "", quantity: "", unit_cost: "", line_total: "", match: "unmatched", candidates: [] };

function InvoiceHistory({ shop }) {
  const [params, setParams] = useSearchParams();
  const [selection, setSelection] = useState(null);
  const [page, setPage] = useState(1);
  const [history, setHistory] = useState(null);
  const [failure, setFailure] = useState(null);
  const path = `shops/${shop.id}/invoices/`;
  const selected = params.get("id") || selection;
  const detail = useResource(/^\d+$/.test(selected ?? "") ? `${path}${selected}/` : null, read);

  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const result = await read(`${path}?page=${page}`, controller.signal);
        if (controller.signal.aborted) return;
        setHistory(result);
        setFailure(null);
        if (result.results.length) setSelection((current) => current ?? String(result.results[0].id));
      } catch (error) {
        if (!controller.signal.aborted) setFailure(error);
      }
      if (!controller.signal.aborted) timer = setTimeout(poll, 2500);
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, page]);

  return <>
    <section className="panel stack">
      <h2>Supplier invoices in {shop.name}</h2>
      <p>Send an invoice from the mobile app while signed in to this shop. It will appear here automatically.</p>
      <Feedback loading={!history && !failure} error={failure} />
      {history?.results.length === 0 && <Feedback>No supplier invoices yet.</Feedback>}
      {history?.results.length > 0 && <div className="table-scroll">
        <table aria-label="Supplier invoices">
          <thead><tr><th>Supplier</th><th>Invoice</th><th>Uploaded (Nepal)</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>{history.results.map((invoice) => (
            <tr key={invoice.id}>
              <th scope="row">{invoice.supplier || "Supplier not read"}</th>
              <td>{invoice.number || "—"}</td><td>{timestamp(invoice.created_at)}</td>
              <td>{invoice.status === "confirmed" ? "Confirmed" : "Needs review"}</td>
              <td><button type="button" className="button secondary" aria-pressed={selected === String(invoice.id)}
                onClick={() => setParams({ id: invoice.id })}>Open</button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>}
      {(history?.previous || history?.next) && <nav className="filter-row" aria-label="Invoice pages">
        <button type="button" className="button secondary" disabled={!history.previous} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page}</span>
        <button type="button" className="button secondary" disabled={!history.next} onClick={() => setPage(page + 1)}>Next</button>
      </nav>}
    </section>
    <Feedback loading={detail.loading} error={detail.error} retry={detail.refresh} />
    {detail.data && <InvoiceReview key={detail.data.id} invoice={detail.data} path={`${path}${detail.data.id}/`} />}
  </>;
}

function InvoiceReview({ invoice, path }) {
  const source = invoice.extracted ?? {};
  const [metadata, setMetadata] = useState(() => Object.fromEntries(
    ["supplier", "number", "invoice_date", "total", "adjustment", "adjustment_note"].map((key) => [key, source[key] ?? ""]),
  ));
  const [lines, setLines] = useState(() => (source.lines ?? []).map((line, index) => ({
    ...line, key: index, product: line.product == null ? "" : String(line.product),
    unit_cost: String(line.unit_cost), line_total: String(line.line_total),
  })));
  const nextLine = useRef(lines.length);
  const request = useRef(null);
  const submitRef = useRef(false);
  const [catalog, setCatalog] = useState(invoice.catalog ?? []);
  const [confirmed, setConfirmed] = useState(invoice.status === "confirmed" ? invoice : null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");

  useEffect(() => () => request.current?.abort(), []);

  if (confirmed) {
    const review = confirmed.reviewed;
    return <section className="panel stack">
      <h2>Invoice #{invoice.id} confirmed</h2>
      <p>{review.supplier} · {review.number} · {review.invoice_date}</p>
      <p>{timestamp(confirmed.confirmed_at)} · {confirmed.confirmed_by}</p>
      <div className="table-scroll">
        <table aria-label="Confirmed invoice items">
          <thead><tr><th>Invoice product</th><th>Catalog product</th><th>Incoming</th><th>Purchase cost</th><th>Line total</th><th>New stock</th></tr></thead>
          <tbody>{review.lines.map((line, index) => <tr key={index}>
            <th scope="row">{line.name}</th><td>{line.catalog_name}</td><td>{line.quantity}</td>
            <td>{money(line.unit_cost)}</td><td>{money(line.line_total)}</td><td>{line.new_stock}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p>Invoice total <strong>{money(review.total)}</strong></p>
      <details><summary>Extracted invoice text</summary><pre className="invoice-source">{confirmed.text}</pre></details>
    </section>;
  }

  const review = prepareInvoice(lines, catalog);
  const parsedTotal = parseAmount(metadata.total);
  const adjustment = parseAmount(metadata.adjustment, true);
  const totalsMatch = parsedTotal !== null && adjustment !== null && review.every((line) => line.lineTotal !== null)
    && review.reduce((sum, line) => sum + line.lineTotal, adjustment) === parsedTotal;
  const canConfirm = Boolean(metadata.supplier.trim() && metadata.number.trim() && metadata.invoice_date && lines.length
    && !review.some((line) => line.error) && totalsMatch && (adjustment === 0n || metadata.adjustment_note.trim()));

  function edit(field, value) {
    setMetadata((previous) => ({ ...previous, [field]: value }));
  }

  function editLine(key, field, value) {
    setLines((previous) => previous.map((line) => line.key === key ? { ...line, [field]: value } : line));
  }

  async function refreshStock() {
    if (submitRef.current) return;
    const controller = new AbortController();
    request.current = controller;
    submitRef.current = true;
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      const fresh = await read(path, controller.signal);
      if (controller.signal.aborted) return;
      if (fresh.status === "confirmed") setConfirmed(fresh);
      else {
        setCatalog(fresh.catalog);
        setNotice("Stock refreshed. Review the expected balances before confirming.");
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure);
    } finally {
      submitRef.current = false;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  async function confirm(event) {
    event.preventDefault();
    if (!canConfirm || submitRef.current) return;
    submitRef.current = true;
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      const done = await write(`${path}confirm/`, { ...metadata, lines: review.map((line) => line.payload) });
      setConfirmed(done);
    } catch (failure) {
      setError(failure);
    } finally {
      submitRef.current = false;
      setBusy(false);
    }
  }

  function textField(field, label, type = "text", maxLength) {
    return <label>{label}<input value={metadata[field]} type={type} maxLength={maxLength}
      onChange={(event) => edit(field, event.target.value)} /></label>;
  }

  return <section className="panel stack">
    <h2>Review invoice #{invoice.id}</h2>
    <p>Uploaded by {invoice.uploaded_by} · {timestamp(invoice.created_at)}</p>
    <p>Check the source invoice before confirming. Purchase costs are recorded on the invoice.</p>
    {source.warnings?.length > 0 && <div className="feedback" role="status">
      <ul>{source.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>
    </div>}
    <details><summary>Extracted invoice text</summary><pre className="invoice-source">{invoice.text}</pre></details>
    <Feedback error={error}>{notice}</Feedback>
    <form className="stack" onSubmit={confirm}>
      <fieldset className="stack invoice-fields" disabled={busy}>
        <legend className="sr-only">Invoice review fields</legend>
        <div className="filter-row">
          {textField("supplier", "Supplier name", "text", 160)}
          {textField("number", "Invoice number", "text", 80)}
          {textField("invoice_date", "Invoice date (Gregorian)", "date")}
          {textField("total", "Invoice total (NPR)", "text", 26)}
          {textField("adjustment", "Charges / discount (NPR)", "text", 27)}
          {textField("adjustment_note", "Adjustment reason", "text", 180)}
        </div>
        <div className="table-scroll">
          <table className="invoice-review" aria-label="Invoice review items">
            <thead><tr><th>Invoice product</th><th>Catalog product</th><th>Current stock</th><th>Incoming</th>
              <th>Purchase cost</th><th>Line total</th><th>Expected stock</th><th>Validation</th><th>Action</th></tr></thead>
            <tbody>{lines.map((line, index) => {
              const result = review[index];
              return <tr key={line.key}>
                <td><input aria-label={`Product name row ${index + 1}`} value={line.name} maxLength={150}
                  onChange={(event) => editLine(line.key, "name", event.target.value)} /></td>
                <td><select aria-label={`Catalog product row ${index + 1}`} value={result.product ? line.product : ""}
                  onChange={(event) => editLine(line.key, "product", event.target.value)}>
                  <option value="">Choose product</option>
                  {catalog.map((product) => <option key={product.id} value={product.id}>{product.name} · #{product.id}
                    {line.candidates.includes(product.id) ? " (suggested)" : ""}</option>)}
                </select></td>
                <td>{result.product?.stock_quantity ?? "—"}</td>
                <td><input aria-label={`Incoming quantity row ${index + 1}`} value={line.quantity} inputMode="numeric"
                  onChange={(event) => editLine(line.key, "quantity", event.target.value)} /></td>
                <td><input aria-label={`Purchase cost row ${index + 1}`} value={line.unit_cost} inputMode="decimal"
                  onChange={(event) => editLine(line.key, "unit_cost", event.target.value)} /></td>
                <td><input aria-label={`Line total row ${index + 1}`} value={line.line_total} inputMode="decimal"
                  onChange={(event) => editLine(line.key, "line_total", event.target.value)} /></td>
                <td>{result.newStock ?? "—"}</td>
                <td>{result.error || "Matched · Ready"}</td>
                <td><button type="button" className="button secondary" aria-label={`Remove row ${index + 1}`}
                  onClick={() => setLines((previous) => previous.filter((item) => item.key !== line.key))}>
                  <Trash2 size={16} aria-hidden="true" /></button></td>
              </tr>;
            })}</tbody>
          </table>
        </div>
        <div className="filter-row">
          <button type="button" className="button secondary" disabled={lines.length >= 100}
            onClick={() => {
              const key = nextLine.current++;
              setLines((previous) => [...previous, { ...emptyLine, key }]);
            }}><Plus size={16} aria-hidden="true" /> Add row</button>
          <button type="button" className="button secondary" onClick={refreshStock}>Refresh stock</button>
          <Link className="text-link" to="/catalog" target="_blank" rel="noopener">Open product catalog</Link>
        </div>
      </fieldset>
      {!totalsMatch && <p>Invoice total must equal the line totals plus charges or discounts.</p>}
      {adjustment !== null && adjustment !== 0n && !metadata.adjustment_note.trim() && <p>Enter a reason for the adjustment.</p>}
      <button className="button self-start" disabled={busy || !canConfirm}>
        {busy ? "Working…" : "Confirm invoice and restock"}
      </button>
    </form>
  </section>;
}

export default function Invoices() {
  const { shop } = useOutletContext();
  return <div className="page stack">
    <h1>Invoice Scanner</h1>
    {shop ? <InvoiceHistory key={shop.id} shop={shop} /> : <p>Select or create a shop to receive invoices.</p>}
  </div>;
}
