import { useEffect, useRef, useState } from "react";
import { createPortal, flushSync } from "react-dom";
import {
  Download, Eye, Printer, CalendarDays,
  ChevronDown, ChevronRight, MoreVertical,
  SlidersHorizontal, ReceiptText, Search
} from "lucide-react";
import ReceiptDocument from "./ReceiptDocument";
import ShareReceipt from "./ShareReceipt";
import { Feedback } from "./Feedback";
import { money, read, withFilters } from "../services/business";
import { receiptFilters, receiptSummary } from "../services/receipts";
import { useResource } from "../services/useResource";
import "./receipt.css";

export default function ReceiptCard({ shop }) {
  const [period, setPeriod] = useState("all");
  const [filters, setFilters] = useState({ period: "all" });
  const [page, setPage] = useState(1);
  const [advanced, setAdvanced] = useState(false);
  const [expanded, setExpanded] = useState({});
  const [menu, setMenu] = useState(null);
  const [preview, setPreview] = useState(null);
  const [printing, setPrinting] = useState(null);
  const [working, setWorking] = useState(false);
  const [actionError, setActionError] = useState("");
  const request = useRef(null);
  const history = useResource(withFilters("receipts/", { shop: shop.id, ...filters, page }), read);

  useEffect(() => {
    const afterPrint = () => setPrinting(null);
    window.addEventListener("afterprint", afterPrint);
    return () => {
      window.removeEventListener("afterprint", afterPrint);
      request.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (menu === null) return;
    function closeOutside(event) {
      if (!event.target.closest(".ro-action-wrap")) setMenu(null);
    }
    function closeOnEscape(event) {
      if (event.key === "Escape") setMenu(null);
    }
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [menu]);

  function changePage(next) {
    setPage(next);
    setMenu(null);
    setExpanded({});
    setPreview(null);
    setActionError("");
  }

  function filter(event) {
    event.preventDefault();
    setFilters(receiptFilters(event.currentTarget));
    changePage(1);
  }

  async function act(number, action) {
    setMenu(null);
    if (request.current) return;
    if (action === "preview" && preview?.id === number) {
      setPreview(null);
      return;
    }

    const controller = new AbortController();
    request.current = controller;
    setWorking(true);
    setActionError("");
    try {
      const receipt = await read(`receipts/${number}/`, controller.signal);
      if (controller.signal.aborted) return;
      if (action === "preview") setPreview(receipt);
      if (action === "download") {
        const { downloadReceipt } = await import("../services/receiptPdf");
        if (!controller.signal.aborted) await downloadReceipt(receipt);
      }
      if (action === "print") {
        await document.fonts.load('16px "Receipt Devanagari"', "नेपाली");
        if (controller.signal.aborted) return;
        flushSync(() => setPrinting(receipt));
        window.print();
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setPrinting(null);
        setActionError(error.status ? error : "Could not open the receipt. Try again.");
      }
    } finally {
      if (!controller.signal.aborted) setWorking(false);
      request.current = null;
    }
  }

  const rows = history.data?.results;
  const visibleRows = rows || [];

  const dateFormatter = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kathmandu",
    day: "numeric",
    month: "long",
    year: "numeric",
  });

  const timeFormatter = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kathmandu",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  });

  const groups = Object.entries(
    visibleRows.reduce((result, receipt) => {
      const date = dateFormatter.format(new Date(receipt.sold_at));
      (result[date] ||= []).push(receipt);
      return result;
    }, {})
  );

  const { total, average } = receiptSummary(visibleRows);

  function quickFilter(value) {
    setPeriod(value);
    setFilters({ period: value });
    changePage(1);
  }

  return (
    <section className="panel stack receipt-card receipt-organized"
      aria-label="Receipt history">

      <header className="ro-header">
        <div>
          <h2>Receipts</h2>
          <p>Manage your transaction history</p>
        </div>
        <ReceiptText size={28} strokeWidth={1.5} />
      </header>

      <div className="ro-summary">
        <div>
          <span>Receipts on page</span>
          <strong>{visibleRows.length}</strong>
        </div>
        <div>
          <span>Page total</span>
          <strong>{money(total)}</strong>
        </div>
        <div>
          <span>Average bill on page</span>
          <strong>{money(average)}</strong>
        </div>
      </div>

      <div className="ro-tabs" aria-label="Quick receipt filters">
        {[
          ["today", "Today"],
          ["yesterday", "Yesterday"],
          ["week", "This week"],
          ["month", "This month"],
          ["all", "All receipts"]
        ].map(([value, label]) => (
          <button key={value} type="button"
            aria-pressed={filters.period === value}
            className={filters.period === value ? "active" : ""}
            disabled={working}
            onClick={() => quickFilter(value)}>
            {label}
          </button>
        ))}
      </div>

      <form className="ro-filter-form" onSubmit={filter}>
        <div className="ro-search-row">
          <label className="ro-search">
            <Search size={18} />
            <input name="number" type="search"
              aria-label="Receipt number"
              placeholder="Search receipt number..."
              maxLength={20} />
          </label>

          <button type="button" className="button secondary"
            aria-expanded={advanced}
            onClick={() => setAdvanced(!advanced)}>
            <SlidersHorizontal size={16} /> Filters
          </button>

          <button type="submit" className="button secondary"
            disabled={working}>
            Apply
          </button>
        </div>

        <div className="ro-advanced" hidden={!advanced}>
          <label>Period
            <select name="period" value={period}
              onChange={(event) => setPeriod(event.target.value)}>
              <option value="all">All receipts</option>
              <option value="today">Today</option>
              <option value="yesterday">Yesterday</option>
              <option value="week">This week</option>
              <option value="month">This month</option>
              <option value="custom">Custom date range</option>
            </select>
          </label>

          {period === "custom" && <>
            <label>Start date
              <input name="start_date" type="date" required />
            </label>
            <label>End date
              <input name="end_date" type="date" required />
            </label>
          </>}

          <label>From time (NPT)
            <input name="start_time" type="time" />
          </label>
          <label>Before time (NPT)
            <input name="end_time" type="time" />
          </label>
        </div>
      </form>

      <Feedback loading={history.loading}
        error={history.error} retry={history.refresh} />
      <Feedback error={actionError} />

      {!history.loading && rows?.length === 0 &&
        <Feedback>No receipts match these filters.</Feedback>}

      {!history.loading && groups.map(([date, items], index) => {
        const open = expanded[date] ?? (index === 0);

        return (
          <div className="ro-group" key={date}>
            <button type="button" className="ro-group-heading"
              aria-expanded={open}
              onClick={() => {
                setMenu(null);
                setExpanded(old => ({ ...old, [date]: !open }));
              }}>

              <CalendarDays size={20} />

              <div className="ro-date">
                <strong>{date}</strong>
                <span>{items.length} receipts on page</span>
              </div>

              <strong>{money(receiptSummary(items).total)}</strong>
              {open ? <ChevronDown size={18} />
                : <ChevronRight size={18} />}
            </button>

            {open && items.map(receipt => (
              <div className="ro-receipt-row" key={receipt.id}>
                <div className="ro-receipt-icon">
                  <ReceiptText size={20} />
                </div>

                <div className="ro-receipt-info">
                  <strong>#{receipt.id}</strong>
                  <time dateTime={receipt.sold_at}>
                    {timeFormatter.format(new Date(receipt.sold_at))}
                  </time>
                </div>

                <strong className="ro-amount">
                  {money(receipt.total)}
                </strong>

                <div className="ro-action-wrap">
                  <button type="button" className="ro-more"
                    aria-label={`Actions for receipt #${receipt.id}`}
                    aria-expanded={menu === receipt.id}
                    disabled={working}
                    onKeyDown={event => {
                      if (event.key === "Escape") setMenu(null);
                    }}
                    onClick={() =>
                      setMenu(menu === receipt.id ? null : receipt.id)
                    }>
                    <MoreVertical size={20} />
                  </button>

                  {menu === receipt.id &&
                    <ReceiptActions number={receipt.id} onAction={act} />
                  }
                </div>
              </div>
            ))}
          </div>
        );
      })}

      {!history.loading && rows?.length > 0 && <>
        <div className="ro-footer">
          Showing {visibleRows.length} receipts · Nepal time
        </div>

        {(history.data.previous || history.data.next) &&
          <nav className="receipt-pagination" aria-label="Receipt pages">
            <button type="button" className="button secondary"
              disabled={!history.data.previous || working}
              onClick={() => changePage(page - 1)}>
              Previous
            </button>
            <span>Page {page}</span>
            <button type="button" className="button secondary"
              disabled={!history.data.next || working}
              onClick={() => changePage(page + 1)}>
              Next
            </button>
          </nav>}
      </>}
      {preview && <div className="stack">
        <div className="table-scroll"><ReceiptDocument receipt={preview} className="receipt-preview" /></div>
        <ShareReceipt key={preview.id} number={preview.id} />
      </div>}
      {printing && createPortal(<ReceiptDocument receipt={printing} className="receipt-print-sheet" />, document.body)}
    </section>
  );
}

function ReceiptActions({ number, onAction }) {
  return (
    <div className="ro-menu">
      <button type="button" onClick={() => onAction(number, "preview")}>
        <Eye size={16} /> Preview receipt
      </button>
      <button type="button" onClick={() => onAction(number, "download")}>
        <Download size={16} /> Download PDF
      </button>
      <button type="button" onClick={() => onAction(number, "print")}>
        <Printer size={16} /> Print receipt
      </button>
    </div>
  );
}
