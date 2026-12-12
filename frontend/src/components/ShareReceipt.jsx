import { useEffect, useRef, useState } from "react";
import { QrCode } from "lucide-react";
import { Feedback } from "./Feedback";
import { write } from "../services/business";
import { receiptDate, sharedReceiptLink } from "../services/receipts";

export default function ShareReceipt({ number }) {
  const [share, setShare] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState(null);
  const canvas = useRef(null);
  const link = share?.link;

  useEffect(() => {
    if (!link) return;
    let disposed = false;
    const target = canvas.current;
    import("qrcode").then(({ default: QRCode }) => {
      if (!disposed) return QRCode.toCanvas(target, link, { width: 224, margin: 4 });
    }).catch(() => {
      if (!disposed) setError("Could not draw the QR code. Copy the receipt link instead.");
    });
    return () => { disposed = true; };
  }, [link]);

  async function update(method) {
    setBusy(true);
    setError(null);
    setMessage("");
    try {
      if (method === "POST") {
        const origin = window.location.origin;
        const receiptUrl = sharedReceiptLink(origin, "");
        const result = await write(`receipts/${number}/share/`, {}, "POST");
        setShare({ link: sharedReceiptLink(receiptUrl, result.token), expires: result.expires_at });
      } else {
        await write(`receipts/${number}/share/`, undefined, "DELETE");
        setShare(null);
        setMessage("Receipt link revoked.");
      }
    } catch (failure) {
      setError(failure.status ? failure : failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack" aria-label="Share receipt">
      <div className="receipt-actions">
        <button type="button" className="button secondary" disabled={busy} onClick={() => update("POST")}>
          <QrCode size={17} aria-hidden="true" />{link ? "Replace receipt link" : "Create receipt QR"}
        </button>
        <button type="button" className="button secondary" disabled={busy} onClick={() => update("DELETE")}>
          Revoke receipt link
        </button>
      </div>
      {share && <>
        <canvas ref={canvas} aria-label="Shared receipt QR code" />
        <label>Customer receipt link<input readOnly value={link} onFocus={(event) => event.currentTarget.select()} /></label>
        <p>Expires {receiptDate(share.expires)} NPT.</p>
        {window.location.protocol === "http:" && <p>This development link is local to this device. Customers need a reachable HTTPS address.</p>}
      </>}
      <Feedback error={error}>{message}</Feedback>
    </section>
  );
}
