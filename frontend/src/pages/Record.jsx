import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import ReceiptCard from "../components/ReceiptCard";
import { Feedback } from "../components/Feedback";
import { read } from "../services/business";
import { useResource } from "../services/useResource";
import SaleForm from "./SaleForm";
import "../styles/record.css";

function RetailRecord({ shop }) {
  const products = useResource("products/", read);
  const [lastSale, setLastSale] = useState(null);
  const list = products.data?.filter(
    (product) => product.shop === shop.id
  );

  return (
    <div className="stack">
      <Feedback>{lastSale && `Sale #${lastSale.id} recorded.`}</Feedback>
      <Feedback
        loading={products.loading}
        error={products.error}
        retry={products.refresh}
      />
      {list?.length === 0 && (
        <section className="panel stack">
          <h2>No products yet</h2>
          <p>Register your products before recording sales.</p>
          <Link className="text-link" to="/catalog">
            Add products
          </Link>
        </section>
      )}
      {list && (
        <SaleForm
          shop={shop}
          products={list}
          onRecord={setLastSale}
          retail
        />
      )}
      <ReceiptCard key={lastSale?.id ?? "history"} shop={shop} />
    </div>
  );
}

export default function Record() {
  const { shop } = useOutletContext();

  return (
    <div className="stack page retail-record">
      <div>
        <h1>Record</h1>
        <p className="record-muted">
          Scan product barcodes to record a customer purchase.
        </p>
      </div>
      {shop ? (
        <RetailRecord key={shop.id} shop={shop} />
      ) : (
        <Link className="text-link" to="/settings">
          Create your first shop
        </Link>
      )}
    </div>
  );
}
