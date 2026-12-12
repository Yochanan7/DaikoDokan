import { useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import DateFilters from "../components/DateFilters";
import { Feedback } from "../components/Feedback";
import { money, quantity, read, saleTotal, timestamp, withFilters } from "../services/business";
import { useResource } from "../services/useResource";
import CSVImport from "./CSVImport";


async function loadSales(path, signal) {
  const [sales, items] = await Promise.all([read(path, signal), read(path.replace(/^sales\//, "sale-items/"), signal)]);
  const bySale = new Map(sales.map((sale) => [sale.id, []]));
  for (const item of items) bySale.get(item.sale)?.push(item);
  return sales.map((sale) => {
    const lines = bySale.get(sale.id);
    return { ...sale, units: lines.reduce((sum, item) => sum + item.quantity, 0), total: saleTotal(lines) };
  });
}

function ShopSales({ shop }) {
  const [dates, setDates] = useState({});
  const [notice, setNotice] = useState("");
  const products = useResource(`products/?shop=${shop.id}`, read);
  const sales = useResource(withFilters("sales/", { shop: shop.id, ...dates }), loadSales);
  const list = products.data?.filter((product) => product.shop === shop.id);

  function recorded(message) {
    setNotice(message);
    sales.refresh();
  }

  return (
    <>
      <Feedback>{notice}</Feedback>
      <Feedback loading={products.loading} error={products.error} retry={products.refresh} />
      {list?.length === 0 && <p><Link className="text-link" to="/catalog">Add a product</Link> before recording or importing sales.</p>}
      {list && (
        <div className="split">

          {list.length > 0 && <CSVImport shop={shop} onImport={recorded} />}
        </div>
      )}
      <section className="panel stack">
        <h2>Transactions in {shop.name}</h2>
        <DateFilters key={JSON.stringify(dates)} dates={dates} apply={setDates} />
        <Feedback loading={sales.loading} error={sales.error} retry={sales.refresh} />
        {sales.data?.length === 0 && <Feedback>No transactions in this date range.</Feedback>}
        {sales.data?.length > 0 && (
          <div className="table-scroll">
            <table aria-label="Sales transactions">
              <thead><tr><th>Sale</th><th>Recorded (Nepal)</th><th>Units</th><th>Total</th></tr></thead>
              <tbody>{sales.data.map((sale) => (
                <tr key={sale.id}><th scope="row">#{sale.id}</th><td>{timestamp(sale.sold_at)}</td>
                  <td>{quantity(sale.units)}</td><td>{money(sale.total)}</td></tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

export default function Sales() {
  const { shop } = useOutletContext();
  return (
    <div className="stack page">
      <div className="section-head">
        <h1>Sales</h1>
        <Link className="button" to="/record">Record new sale</Link>
      </div>
      {shop ? <ShopSales key={shop.id} shop={shop} />
        : <p><Link className="text-link" to="/settings">Create a shop</Link> to record sales.</p>}
    </div>
  );
}
