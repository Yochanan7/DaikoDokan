import { useEffect, useId, useRef, useState } from "react";
import { Search, ChevronDown, Check } from "lucide-react";
import { money } from "../services/business";

export default function TransactionProductSelect({
  products, value, onChange, disabled, label
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const root = useRef(null);
  const trigger = useRef(null);
  const search = useRef(null);
  const listId = useId();

  const selected = products.find(
    p => String(p.id) === String(value)
  );

  const filtered = products.filter(p =>
    `${p.name} ${p.barcode ?? ""}`
      .toLowerCase()
      .includes(query.trim().toLowerCase())
  );

  useEffect(() => {
    function outside(event) {
      if (!root.current?.contains(event.target)) {
        setOpen(false);
      }
    }
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener(
      "pointerdown", outside
    );
  }, []);

  useEffect(() => {
    if (open && !disabled) search.current?.focus();
  }, [open, disabled]);

  useEffect(() => {
    if (open) {
      document.getElementById(
        `${listId}-${active}`
      )?.scrollIntoView({ block: "nearest" });
    }
  }, [open, active, listId]);

  function choose(product) {
    if (!product || disabled) return;
    onChange(String(product.id));
    setOpen(false);
    setQuery("");
    trigger.current?.focus();
  }

  function keyboard(event) {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      trigger.current?.focus();
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive(i => Math.min(i + 1,
        Math.max(0, filtered.length - 1)));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive(i => Math.max(0, i - 1));
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(filtered[active]);
    } else if (event.key === "Tab") {
      setOpen(false);
    }
  }

  return (
    <div className="transaction-select" ref={root}>
      <button
        ref={trigger}
        type="button"
        className="transaction-select-trigger"
        aria-label={label}
        aria-haspopup="listbox"
        aria-expanded={open && !disabled}
        aria-controls={open && !disabled ? listId : undefined}
        disabled={disabled}
        onClick={() => {
          setQuery("");
          setActive(0);
          setOpen(v => !v);
        }}
      >
        <span className="transaction-select-value">
          <strong>{selected?.name ?? "Choose a product"}</strong>
          {selected && (
            <small>{money(selected.price)} each</small>
          )}
        </span>
        <ChevronDown size={16} aria-hidden="true" />
      </button>

      {open && !disabled && (
        <div className="transaction-select-popup">
          <div className="transaction-select-search">
            <Search size={16} aria-hidden="true" />
            <input
              ref={search}
              type="text"
              role="combobox"
              aria-label="Search products"
              aria-expanded="true"
              aria-controls={listId}
              aria-autocomplete="list"
              aria-activedescendant={
                filtered.length ? `${listId}-${active}` : undefined
              }
              placeholder="Search name or barcode..."
              value={query}
              onKeyDown={keyboard}
              onChange={event => {
                setQuery(event.target.value);
                setActive(0);
              }}
            />
          </div>

          <small className="transaction-select-count">
            {filtered.length} products available
          </small>

          <div
            id={listId}
            role="listbox"
            aria-label="Products"
            className="transaction-select-results"
          >
            {filtered.map((product, index) => (
              <div
                key={product.id}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={String(product.id) === String(value)}
                className="transaction-select-option"
                data-active={index === active}
                onPointerMove={() => setActive(index)}
                onMouseDown={event => event.preventDefault()}
                onClick={() => choose(product)}
              >
                <span>
                  <strong>{product.name}</strong>
                  <small>{money(product.price)} each</small>
                  {product.barcode && (
                    <small>Barcode: {product.barcode}</small>
                  )}
                </span>
                {String(product.id) === String(value) && (
                  <Check size={16} aria-hidden="true" />
                )}
              </div>
            ))}
            {!filtered.length && (
              <p className="transaction-select-empty">
                No products found.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
