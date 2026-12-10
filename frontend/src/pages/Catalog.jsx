import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Feedback } from "../components/Feedback";
import BarcodeCamera from "../components/BarcodeCamera";
import { money, read, write } from "../services/business";
import { useResource } from "../services/useResource";

function ShopForm({ onCreate }) {
  const [state, setState] = useState({});

  async function submit(event) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setState({ pending: true });
    try {
      onCreate(await write("shops/", fields));
    } catch (error) {
      setState({ error });
    }
  }

  return (
    <section className="panel stack">
      <h2>Create a shop</h2>
      <Feedback error={state.error} />
      <form className="filter-row" onSubmit={submit}>
        <label>Shop name<input name="name" required maxLength={150} /></label>
        <label>Address<input name="address" required maxLength={255} /></label>
        <button className="button" disabled={state.pending}>{state.pending ? "Creating…" : "Create shop"}</button>
      </form>
    </section>
  );
}

function ProductForm({ shop, product, onSave, onCancel }) {
  const [state, setState] = useState({});
  const [barcode, setBarcode] = useState(product?.barcode ?? "");
  const [cameraOpen, setCameraOpen] = useState(false);

  function captureBarcode(raw) {
    const code = raw.trim();
    if (!code || code.length > 64) {
      setState({ error: "This barcode is not supported. Scan another barcode." });
      return;
    }
    setBarcode(code);
    setState({});
  }

  async function submit(event) {
    event.preventDefault();
    if (cameraOpen || state.pending) return;
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    if (barcode !== (product?.barcode ?? "")) fields.barcode = barcode || null;
    setState({ pending: true });
    try {
      if (product) {
        await write(`products/${product.id}/`, fields, "PATCH");
      } else {
        await write("products/", { ...fields, shop: shop.id });
        form.reset();
        setBarcode("");
      }
      setState({});
      onSave();
    } catch (error) {
      setState({ error });
    }
  }

  return (
    <section className="panel stack">
      <h2>{product ? `Edit ${product.name}` : "Add a product"}</h2>
      <Feedback error={state.error} />
      <form className="stack" onSubmit={submit}>
        <div className="filter-row">
          <label>Product name<input name="name" defaultValue={product?.name} maxLength={150} required /></label>
          <label>Price (NPR)<input name="price" type="number" min="0" max="99999999.99"
            step="0.01" defaultValue={product?.price} required /></label>
        </div>
        <div className="stack">
          <strong>Product barcode (optional)</strong>
          <BarcodeCamera onScan={captureBarcode} active={cameraOpen} onActiveChange={setCameraOpen}
            disabled={state.pending} />
          <p aria-live="polite">{barcode || "No barcode scanned yet."}</p>
          {barcode && <button className="button secondary self-start" type="button" disabled={cameraOpen || state.pending}
            onClick={() => setBarcode("")}>Remove barcode</button>}
        </div>
        <div className="filter-row">
          <button className="button" disabled={state.pending || cameraOpen}>{state.pending ? "Saving…" : product ? "Save product" : "Add product"}</button>
          {product && <button className="button secondary" type="button" onClick={onCancel} disabled={state.pending}>Cancel</button>}
        </div>
      </form>
    </section>
  );
}

function Products({ shop }) {
  const products = useResource("products/", read);
  const [editing, setEditing] = useState(null);
  const [notice, setNotice] = useState("");
  const list = products.data?.filter((product) => product.shop === shop.id);

  function saved() {
    setNotice(editing ? "Product updated." : "Product added.");
    setEditing(null);
    products.refresh();
  }

  return (
    <>
      <ProductForm key={editing?.id ?? "new"} shop={shop} product={editing} onSave={saved} onCancel={() => setEditing(null)} />
      <Feedback>{notice}</Feedback>
      <section className="panel stack">
        <div className="section-head"><h2>Products in {shop.name}</h2><Link className="text-link" to="/inventory">Manage stock</Link></div>
        <Feedback loading={products.loading} error={products.error} retry={products.refresh} />
        {list?.length === 0 && <Feedback>No products yet. Add your first product above.</Feedback>}
        {list?.length > 0 && (
          <div className="table-scroll">
            <table aria-label="Shop products">
              <thead><tr><th>Product</th><th>Product ID</th><th>Barcode</th><th>Price</th><th>Action</th></tr></thead>
              <tbody>{list.map((product) => (
                <tr key={product.id}>
                  <th scope="row">{product.name}</th><td>{product.id}</td><td>{product.barcode || "—"}</td><td>{money(product.price)}</td>
                  <td><button className="button secondary" type="button" aria-label={`Edit ${product.name}`}
                    onClick={() => { setEditing(product); setNotice(""); }}>Edit</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

export default function Catalog() {
  const { shop, setSelected, refreshShops } = useOutletContext();
  return (
    <div className="stack page">
      <h1>Shops & products</h1>
      {!shop && <p>Create your first shop to add products, track stock, and record sales.</p>}
      <ShopForm key={`shop-form-${shop?.id ?? "empty"}`} onCreate={(created) => { setSelected(created.id); refreshShops(); }} />
      {shop && <Products key={`products-${shop.id}`} shop={shop} />}
    </div>
  );
}
