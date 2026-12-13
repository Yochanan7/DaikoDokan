import { useEffect, useEffectEvent, useRef, useState } from "react";
import { CircleAlert, Smartphone } from "lucide-react";
import { closePairing, createPairing, pairingLink, readPairing, scannerOrigin } from "../services/scanner";
import "./mobile-scanner.css";

const terminal = new Set(["closed", "expired", "unavailable"]);
const connectionText = {
  waiting: "Waiting for the phone to pair",
  connected: "Mobile scanner connected",
  offline: "Scanner offline. Reopen Scan & Sell and check for pending scans before checkout.",
  draining: "Finishing pending scans…",
  closed: "Mobile scanner disconnected",
  expired: "Scanner session expired. Connect again.",
  unavailable: "Scanner session unavailable. Connect again.",
};

function PairingCode({ link }) {
  const canvas = useRef(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let disposed = false;
    const target = canvas.current;
    import("qrcode")
      .then(({ default: QRCode }) => QRCode.toCanvas(target, link, { width: 240, margin: 4 }))
      .catch(() => {
        if (!disposed) setMessage("Could not draw the QR code. Copy the pairing link instead.");
      });
    return () => { disposed = true; };
  }, [link]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setMessage("Pairing link copied.");
    } catch {
      setMessage("Select the pairing link and copy it manually.");
    }
  }

  return (
    <div className="stack mobile-pairing-code">
      <p>Open Scan &amp; Sell and scan this QR code within five minutes.</p>
      {new URL(link).protocol === "http:" && (
        <p>Loopback-only development is available on this device. Use one configured HTTPS origin for a phone on the network.</p>
      )}
      <canvas ref={canvas} width="240" height="240" aria-label="Mobile scanner pairing QR code" />
      <label>Pairing link<input value={link} readOnly onFocus={(event) => event.target.select()} /></label>
      <button type="button" className="button secondary self-start" onClick={copy}>Copy pairing link</button>
      <span role="status">{message}</span>
    </div>
  );
}

export default function MobileScannerConnection({ shop, onEvents }) {
  const [pairing, setPairing] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const createRequest = useRef(null);
  const consume = useEffectEvent(onEvents);
  const id = pairing?.id;

  useEffect(() => () => createRequest.current?.abort(), []);

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    let cursor = "0";
    let timer;
    let finished = false;

    function revoke() {
      if (!finished) void closePairing(id).catch(() => {});
    }

    async function poll() {
      let interval = 750;
      const timeout = AbortSignal.timeout(8000);
      const { signal } = controller;
      try {
        const data = await readPairing(id, cursor, AbortSignal.any([signal, timeout]));
        if (signal.aborted) return;
        setError("");
        const consumed = !data.events.length || consume(data.events);
        if (consumed && data.events.length) cursor = data.events.at(-1).id;
        const drained = consumed && !data.has_more;
        setStatus(terminal.has(data.status) && !drained ? "draining" : data.status);
        if (terminal.has(data.status) && drained) {
          finished = true;
          return;
        }
        if (consumed && data.has_more) interval = 150;
      } catch (failure) {
        if (signal.aborted) return;
        if ([401, 403, 404].includes(failure.status)) {
          setStatus("unavailable");
          finished = true;
          return;
        }
        setError("Lost communication with the scan server. Retrying…");
        interval = 2000;
      }
      timer = setTimeout(poll, interval);
    }

    window.addEventListener("pagehide", revoke);
    void poll();
    return () => {
      window.removeEventListener("pagehide", revoke);
      controller.abort();
      clearTimeout(timer);
      revoke();
    };
  }, [id]);

  async function connect() {
    if (createRequest.current || busy) return;
    const controller = new AbortController();
    createRequest.current = controller;
    setBusy(true);
    setError("");
    try {
      const origin = scannerOrigin(window.location.origin);
      // Validate the origin before creating a server-side pairing.
      pairingLink(origin, { id: "", claim_token: "" });
      const created = await createPairing(shop.id, controller.signal);
      if (controller.signal.aborted) return;
      setStatus("waiting");
      setPairing({ id: created.id, link: pairingLink(origin, created) });
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure.status || failure instanceof TypeError ? "Could not start mobile pairing. Try again." : failure.message);
      }
    } finally {
      if (!controller.signal.aborted) setBusy(false);
      createRequest.current = null;
    }
  }

  async function disconnect() {
    setBusy(true);
    try {
      await closePairing(id);
      // Keep polling with the original cursor until all accepted events are consumed.
      setError("");
    } catch {
      setError("Could not disconnect the scanner. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack mobile-scanner-connection" aria-label="Mobile scanner">
      {(!id || terminal.has(status)) ? (
        <button type="button" className="button secondary self-start" disabled={busy} onClick={connect}>
          <Smartphone size={18} aria-hidden="true" /> {busy ? "Connecting…" : "Connect Mobile Scanner"}
        </button>
      ) : (
        <button type="button" className="button secondary self-start" disabled={busy} onClick={disconnect}>
          {busy ? "Disconnecting…" : "Disconnect scanner"}
        </button>
      )}
      {status && <p className="mobile-scanner-connection-status" data-state={status} role="status">{connectionText[status]}</p>}
      {status === "waiting" && pairing && <PairingCode key={id} link={pairing.link} />}
      {error && <p className="mobile-scan-notice" data-tone="error" role="alert">
        <CircleAlert size={20} aria-hidden="true" />{error}
      </p>}
    </section>
  );
}
