import { useOutletContext } from "react-router-dom";
import { ShopForm } from "./Catalog";

export default function Settings() {
  const { shop, shops, setSelected, refreshShops } = useOutletContext();

  return (
    <div className="stack page">
      <h1>Settings</h1>

      {shop && (
        <section className="panel stack">
          <h2>Active shop</h2>
          <strong>{shop.name}</strong>
          <p>{shop.address}</p>
        </section>
      )}

      <ShopForm
        key={`shop-form-${shop?.id ?? "empty"}`}
        onCreate={(created) => {
          setSelected(created.id);
          refreshShops();
        }}
      />

      <section className="panel stack">
        <h2>Your shops</h2>
        {shops.map((entry) => (
          <div className="section-head" key={entry.id}>
            <div>
              <strong>{entry.name}</strong>
              <p>{entry.address}</p>
            </div>
            <button
              className="button secondary"
              disabled={entry.id === shop?.id}
              onClick={() => setSelected(entry.id)}
            >
              {entry.id === shop?.id ? "Active" : "Switch shop"}
            </button>
          </div>
        ))}
      </section>
    </div>
  );
}
