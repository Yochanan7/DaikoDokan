import { useState } from "react";
import { Download } from "lucide-react";
import { Feedback } from "../components/Feedback";
import ReceiptDocument from "../components/ReceiptDocument";
import { apiRequest } from "../services/api";
import { useResource } from "../services/useResource";

function load(token, signal) {
  // The fragment is never sent in the page URL. This request carries the
  // receipt credential only and does not use an account session.
  return apiRequest("receipts/public/", {
    method: "POST", json: { token }, signal, credentials: "omit", csrf: false,
  });
}

export default function PublicReceipt() {
  const token = window.location.hash.slice(1);
  const valid = /^[A-Za-z0-9_-]{43}$/.test(token);
  const receipt = useResource(valid ? token : null, load);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    setWorking(true);
    setError("");
    try {
      const { downloadReceipt } = await import("../services/receiptPdf");
      await downloadReceipt(receipt.data);
    } catch {
      setError("Could not download this receipt. Try again.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <main className="page stack public-receipt">
      <h1>Sales receipt</h1>
      <Feedback loading={receipt.loading}
        error={!valid || receipt.error?.status === 404 ? "This receipt link is unavailable or expired." : receipt.error} />
      {receipt.data && <>
        <ReceiptDocument receipt={receipt.data} className="receipt-preview" />
        <button type="button" className="button self-start" disabled={working} onClick={download}>
          <Download size={16} aria-hidden="true" /> Download PDF
        </button>
        <Feedback error={error} />
      </>}
    </main>
  );
}
