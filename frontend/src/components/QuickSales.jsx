import { useState } from "react";
import { money } from "../services/business";

export default function QuickSales({ products, disabled, onAdd }) {
  const [selected, setSelected] = useState("");
  const [search, setSearch] = useState("");
  const menu = products.filter((product) => product.menu_category);
  if (!menu.length) return null;
  const categories = [...new Set(menu.map((item) => item.menu_category))].sort();
  const category = categories.includes(selected) ? selected : "";
  const visible = menu.filter((item) =>
    (!category || item.menu_category === category) &&
    item.name.toLowerCase().includes(search.toLowerCase().trim()));

  return (
    <section className="panel stack quick-sales" aria-label="Canteen quick sales">
      <h2>Quick sales</h2>
      <label>Search menu
        <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
      </label>
      <div className="menu-categories">
        {["", ...categories].map((name) => (
          <button type="button" key={name} aria-pressed={category === name}
            className={category === name ? "button" : "button secondary"}
            onClick={() => setSelected(name)}>{name || "All items"}</button>
        ))}
      </div>
      <div className="record-products">
        {visible.map((product) => (
          <button className="record-product" key={product.id} type="button"
            disabled={disabled} onClick={() => onAdd(product)}>
            <strong>{product.name}</strong>
            <span>{product.menu_category}</span>
            {money(product.price)}
          </button>
        ))}
      </div>
      {!visible.length && <p>No matching menu items.</p>}
    </section>
  );
}
