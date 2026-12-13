import { apiRequest } from "./api";
import { addScannedProduct } from "./business";

function validateOrigin(origin) {
  const url = new URL(origin);
  const local = ["localhost", "127.0.0.1"].includes(url.hostname) && url.protocol === "http:";
  if (url.protocol !== "https:" && !local) {
    throw new Error("Open Daiko Dokan over HTTPS or on localhost to pair a mobile scanner.");
  }
  if (url.username || url.password || url.search || url.hash || url.pathname !== "/") {
    throw new Error("Configure Daiko Dokan with an origin containing only scheme, host and port.");
  }
  return url;
}

export function scannerOrigin(windowOrigin, configuredOrigin = import.meta.env.VITE_DAIKO_PUBLIC_ORIGIN) {
  const configured = (configuredOrigin || "").trim();
  return validateOrigin(configured || windowOrigin).origin;
}

export function pairingLink(origin, pairing) {
  const url = validateOrigin(origin);
  url.hash = `scanner=${pairing.id}.${pairing.claim_token}`;
  return url.href;
}

export function createPairing(shop, signal) {
  return apiRequest("scanner/pairings/", { method: "POST", json: { shop }, signal });
}

export function readPairing(id, after, signal) {
  return apiRequest(`scanner/pairings/${id}/?after=${after}`, { signal });
}

export function closePairing(id) {
  return apiRequest(`scanner/pairings/${id}/`, { method: "DELETE", keepalive: true });
}

export function applyMobileScans(lines, events, nextLine) {
  let draft = lines;
  const products = new Map();
  const notices = [];
  for (const { id, barcode, product } of events) {
    if (!product) {
      notices.push({ id, barcode, tone: "warning", text: `Barcode ${barcode} is not registered in this shop.` });
      continue;
    }
    try {
      draft = addScannedProduct(draft, product, nextLine++);
      products.set(product.id, product);
      const line = draft.find((item) => item.product === String(product.id));
      notices.push({ id, lineId: line.id, tone: "success", text: `${product.name} added · quantity ${line.quantity}` });
    } catch (error) {
      notices.push({ id, tone: "warning", text: `${product.name}: ${error.message}` });
    }
  }
  return { lines: draft, products, notices, nextLine };
}
