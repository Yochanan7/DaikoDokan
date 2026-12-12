import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Feedback } from "../components/Feedback";
import ProductForm from "../components/ProductForm";
import { money, read, write } from "../services/business";
import { useResource } from "../services/useResource";

export function ShopForm({ onCreate }) {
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

function Products({ shop }) {
  const products = useResource("products/", read);
  const [editing, setEditing] = useState(null);
  const [search, setSearch] = useState("");
  const [notice, setNotice] = useState("");
  const list = products.data?.filter((product) =>
    product.shop === shop.id &&
    `${product.name} ${product.barcode || ""}`
      .toLowerCase().includes(search.toLowerCase())
  );

  function saved() {
    setNotice(editing ? "Product updated." : "Product added.");
    setEditing(null);
    products.refresh();
  }

  return (
    <>
      <ProductForm key={editing?.id ?? "new"} shop={shop} product={editing} onSave={saved} onCancel={editing ? () => setEditing(null) : undefined} />
      <Feedback>{notice}</Feedback>
      <section className="panel stack">
        <div className="section-head"><h2>Products in {shop.name}</h2><Link className="text-link" to="/inventory">Manage stock</Link></div>
        <label>Search products
          <input
            placeholder="Search by name or barcode"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <Feedback loading={products.loading} error={products.error} retry={products.refresh} />
        {list?.length === 0 && <Feedback>No matching products.</Feedback>}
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
  const { shop } = useOutletContext();
  return (
    <div className="stack page">
      <h1>Products</h1>
      {!shop && <p>Create your first shop to add products, track stock, and record sales.</p>}
      {!shop && <Link className="text-link" to="/settings">Create a shop</Link>}
      {shop && <Products key={`products-${shop.id}`} shop={shop} />}
    </div>
  );
}
