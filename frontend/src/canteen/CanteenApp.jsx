import { useState } from "react";
import {
  ShoppingCart, Utensils, LayoutDashboard,
  Plus, Minus, Search, CheckCircle, Trash2
} from "lucide-react";
import "./canteen.css";

const initialProducts = [
  { id: 1, name: "Chicken Momo", price: 120, category: "Snacks" },
  { id: 2, name: "Veg Momo", price: 80, category: "Snacks" },
  { id: 3, name: "Chowmein", price: 100, category: "Snacks" },
  { id: 4, name: "Samosa", price: 25, category: "Snacks" },
  { id: 5, name: "Milk Tea", price: 25, category: "Hot Drinks" },
  { id: 6, name: "Coffee", price: 60, category: "Hot Drinks" },
  { id: 7, name: "Cold Drink", price: 50, category: "Cold Drinks" },
  { id: 8, name: "Chicken Khana", price: 180, category: "Meals" },
  { id: 9, name: "Veg Khana", price: 130, category: "Meals" },
];

const money = paisa =>
  `Rs. ${(paisa / 100).toLocaleString("en-NP", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  })}`;

export default function CanteenApp() {
  const [page, setPage] = useState("Quick Sales");
  const [products, setProducts] = useState(initialProducts);
  const [cart, setCart] = useState({});
  const [category, setCategory] = useState("All");
  const [search, setSearch] = useState("");
  const [sales, setSales] = useState([]);
  const [notice, setNotice] = useState("");
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({
    name: "", price: "", category: ""
  });

  const categories = [
    "All", ...new Set(products.map(p => p.category))
  ];

  const visibleProducts = products.filter(p =>
    !p.inactive &&
    (category === "All" || p.category === category) &&
    p.name.toLowerCase().includes(search.toLowerCase())
  );

  const order = Object.values(cart);
  const total = order.reduce(
    (sum, p) => sum + p.paisa * p.quantity, 0
  );
  const revenue = sales.reduce((sum, s) => sum + s.total, 0);

  function addProduct(product) {
    setNotice("");
    setCart(previous => ({
      ...previous,
      [product.id]: {
        ...product,
        paisa: Math.round(product.price * 100),
        quantity: Math.min(
          (previous[product.id]?.quantity || 0) + 1, 999
        )
      }
    }));
  }

  function changeQuantity(id, change) {
    setCart(previous => {
      if (!previous[id]) return previous;
      const next = { ...previous };
      const quantity = next[id].quantity + change;
      if (quantity <= 0) delete next[id];
      else next[id] = {
        ...next[id], quantity: Math.min(quantity, 999)
      };
      return next;
    });
  }

  function confirmSale() {
    if (!order.length) return;
    setSales(previous => [
      ...previous,
      { id: crypto.randomUUID(), items: order, total }
    ]);
    setCart({});
    setNotice(`Demo sale completed: ${money(total)}`);
  }

  function saveProduct(event) {
    event.preventDefault();

    const name = form.name.trim();
    const category = form.category.trim();
    const price = Number(form.price);

    if (!name || !category || !Number.isFinite(price) ||
        price <= 0 || price > 1000000) return;

    const product = {
      id: editing ?? crypto.randomUUID(),
      inactive: products.find(p => p.id === editing)?.inactive ?? false,
      name,
      category,
      price: Math.round(price * 100) / 100
    };

    setProducts(previous => editing !== null
      ? previous.map(p => p.id === editing ? product : p)
      : [...previous, product]
    );

    setCart({});
    setEditing(null);
    setForm({ name: "", price: "", category: "" });
    setCategory("All");
  }

  function toggleProduct(product) {
    if (!product.inactive && !window.confirm(
      `Remove ${product.name} from Quick Sales?`
    )) return;

    setProducts(previous => previous.map(p =>
      p.id === product.id
        ? { ...p, inactive: !p.inactive }
        : p
    ));

    setCart(previous => {
      const next = { ...previous };
      delete next[product.id];
      return next;
    });
  }

  function editProduct(product) {
    setEditing(product.id);
    setForm({
      name: product.name,
      price: String(product.price),
      category: product.category
    });
  }

  const navigation = [
    { name: "Dashboard", Icon: LayoutDashboard },
    { name: "Quick Sales", Icon: ShoppingCart },
    { name: "Menu Management", Icon: Utensils }
  ];

  return (
    <div className="ct-app">
      <aside className="ct-sidebar">
        <div className="ct-brand">
          <Utensils size={25} />
          <div>
            <strong>Daiko Dokan</strong>
            <small>Canteen / Hotel</small>
          </div>
        </div>

        <nav>
          {navigation.map(({ name, Icon }) => (
            <button key={name}
              className={page === name ? "ct-active" : ""}
              onClick={() => setPage(name)}>
              <Icon size={19} /> {name}
            </button>
          ))}
        </nav>

        <div className="ct-preview-label">
          CR-002 · Frontend preview
        </div>
      </aside>

      <main className="ct-main">
        <header className="ct-header">
          <div>
            <span className="ct-muted">Canteen workspace</span>
            <h1>{page}</h1>
          </div>
          <span className="ct-status">Demo mode</span>
        </header>

        {page === "Dashboard" && (
          <>
            <div className="ct-stats">
              {[
                ["Session revenue", money(revenue)],
                ["Completed orders", sales.length],
                ["Menu products", products.length],
                ["Food categories", categories.length - 1]
              ].map(([label, value]) => (
                <div className="ct-panel" key={label}>
                  <span className="ct-muted">{label}</span>
                  <h2>{value}</h2>
                </div>
              ))}
            </div>

            <button className="ct-primary ct-start"
              onClick={() => setPage("Quick Sales")}>
              <ShoppingCart /> Start Quick Sale
            </button>

            <section className="ct-panel">
              <h2>Recent transactions</h2>
              {!sales.length && <p>No sales recorded yet.</p>}
              {[...sales].reverse().map((sale, index) => (
                <div className="ct-order-row" key={sale.id}>
                  <span>Order #{sales.length - index}</span>
                  <strong>{money(sale.total)}</strong>
                </div>
              ))}
            </section>
          </>
        )}

        {page === "Quick Sales" && (
          <div className="ct-sales-layout">
            <section>
              <div className="ct-search">
                <Search size={20} />
                <input placeholder="Search food products..."
                  value={search}
                  onChange={e => setSearch(e.target.value)} />
              </div>

              <div className="ct-filters">
                {categories.map(c => (
                  <button key={c}
                    className={category === c ? "ct-selected" : ""}
                    onClick={() => setCategory(c)}>
                    {c}
                  </button>
                ))}
              </div>

              <div className="ct-products">
                {visibleProducts.map(product => (
                  <button className="ct-product"
                    key={product.id}
                    onClick={() => addProduct(product)}>
                    <div className="ct-product-top">
                      <Utensils size={24} />
                      {cart[product.id]
                        ? <span className="ct-count">
                            {cart[product.id].quantity}
                          </span>
                        : <Plus size={19} />}
                    </div>
                    <strong>{product.name}</strong>
                    <small>{product.category}</small>
                    <b>{money(Math.round(product.price * 100))}</b>
                  </button>
                ))}
              </div>

              {!visibleProducts.length &&
                <p>No matching food products.</p>}
            </section>

            <section className="ct-panel ct-cart">
              <div className="ct-cart-header">
                <h2>Current order</h2>
                <button className="ct-icon-button"
                  aria-label="Clear order"
                  disabled={!order.length}
                  onClick={() => {
                    setCart({});
                    setNotice("");
                  }}>
                  <Trash2 size={18} />
                </button>
              </div>

              {!order.length && (
                <div className="ct-empty">
                  <ShoppingCart size={38} />
                  <p>Tap a food item to start an order.</p>
                </div>
              )}

              {order.map(item => (
                <div className="ct-cart-item" key={item.id}>
                  <strong>{item.name}</strong>
                  <div className="ct-order-row">
                    <div className="ct-quantity">
                      <button aria-label={`Remove one ${item.name}`}
                        onClick={() => changeQuantity(item.id, -1)}>
                        <Minus size={16} />
                      </button>
                      <span>{item.quantity}</span>
                      <button aria-label={`Add one ${item.name}`}
                        onClick={() => changeQuantity(item.id, 1)}>
                        <Plus size={16} />
                      </button>
                    </div>
                    <strong>
                      {money(item.paisa * item.quantity)}
                    </strong>
                  </div>
                </div>
              ))}

              <div className="ct-total">
                <span>Total payable</span>
                <strong>{money(total)}</strong>
              </div>

              <button className="ct-primary"
                disabled={!order.length}
                onClick={confirmSale}>
                Confirm Sale
              </button>

              {notice && (
                <div className="ct-notice" role="status">
                  <CheckCircle size={20} /> {notice}
                </div>
              )}
            </section>
          </div>
        )}

        {page === "Menu Management" && (
          <div className="ct-menu-layout">
            <form className="ct-panel ct-form"
              onSubmit={saveProduct}>
              <h2>{editing !== null ? "Edit item" : "Add food item"}</h2>

              <label>Food name
                <input required maxLength={100}
                  placeholder="e.g. Chicken Momo"
                  value={form.name}
                  onChange={e => setForm({
                    ...form, name: e.target.value
                  })} />
              </label>

              <label>Price (NPR)
                <input required type="number"
                  min="0.01" max="1000000" step="0.01"
                  placeholder="120"
                  value={form.price}
                  onChange={e => setForm({
                    ...form, price: e.target.value
                  })} />
              </label>

              <label>Food category
                <input required maxLength={60}
                  list="ct-categories"
                  placeholder="e.g. Snacks"
                  value={form.category}
                  onChange={e => setForm({
                    ...form, category: e.target.value
                  })} />
                <datalist id="ct-categories">
                  {categories.filter(c => c !== "All").map(c =>
                    <option key={c} value={c} />
                  )}
                </datalist>
              </label>

              <button className="ct-primary">
                {editing !== null ? "Update item" : "Add item"}
              </button>
              {editing !== null && (
                <button type="button" onClick={() => {
                  setEditing(null);
                  setForm({ name: "", price: "", category: "" });
                }}>Cancel editing</button>
              )}
            </form>

            <section className="ct-panel">
              <div className="ct-menu-heading">
                <h2>My Menu</h2>
                <span className="ct-muted">
                  {products.length} products · {categories.length - 1} categories
                </span>
              </div>

              {categories.filter(c => c !== "All").map(c => {
                const group = products.filter(p => p.category === c);

                return (
                  <details className="ct-menu-group" key={c}>
                    <summary>
                      <div className="ct-group-title">
                        <Utensils size={20} />
                        <div>
                          <strong>{c}</strong>
                          <small>{group.length} products</small>
                        </div>
                      </div>
                      <span className="ct-group-arrow">⌄</span>
                    </summary>

                    <div className="ct-group-items">
                      {group.map(product => (
                        <div className="ct-menu-item" key={product.id}>
                          <div>
                            <strong>{product.name}</strong>
                            <small>
                              {product.inactive ? "Inactive" : "Available"}
                            </small>
                          </div>

                          <b>{money(Math.round(product.price * 100))}</b>

                          <button onClick={() => editProduct(product)}>
                            Edit
                          </button>

                          <button
                            className={product.inactive ? "ct-restore" : "ct-remove"}
                            onClick={() => toggleProduct(product)}>
                            {product.inactive ? "Restore" : "Remove"}
                          </button>
                        </div>
                      ))}
                    </div>
                  </details>
                );
              })}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
