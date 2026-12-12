import { money, quantity } from "../services/business";
import { receiptDate } from "../services/receipts";
import "./receipt.css";

export default function ReceiptDocument({ receipt, className }) {
  return (
    <article className={`receipt-document ${className}`} aria-label={`Receipt #${receipt.id}`}>
      <h3>{receipt.shop_name}</h3>
      <p>Receipt #{receipt.id}</p>
      <p><time dateTime={receipt.sold_at}>{receiptDate(receipt.sold_at)} NPT</time></p>
      <table aria-label="Receipt items">
        <thead><tr><th>Product</th><th>Qty</th><th>Unit price</th><th>Amount</th></tr></thead>
        <tbody>
          {receipt.items.map((item, index) => (
            <tr key={index}>
              <th scope="row">{item.name}</th>
              <td>{quantity(item.quantity)}</td>
              <td>{money(item.unit_price)}</td>
              <td>{money(item.total)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot><tr><th scope="row" colSpan="3">Total</th><td>{money(receipt.total)}</td></tr></tfoot>
      </table>
    </article>
  );
}

