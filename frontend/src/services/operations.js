// An expired login or gateway timeout can interrupt a retry of a committed
// write. Keep the original ID until the API confirms or rejects the operation.
export function operationRejected(error) {
  return [400, 409, 422].includes(error.status) && error.data != null;
}

export function pendingOperation(key, storage) {
  try {
    const prior = JSON.parse((storage ?? window.sessionStorage).getItem(key));
    if (typeof prior?.id === "string" && typeof prior.signature === "string") return prior;
  } catch {
    // In restricted browsers a mounted form can still retry in memory.
  }
  return null;
}

export function beginOperation(key, signature, previous, storage) {
  previous ??= pendingOperation(key, storage);
  if (previous?.signature === signature && typeof previous.id === "string") return previous;

  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  const attempt = { signature, id: `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}` };
  try {
    (storage ?? window.sessionStorage).setItem(key, JSON.stringify(attempt));
  } catch {
    // Storage may be disabled in the browser.
  }
  return attempt;
}

export function finishOperation(key, id, storage) {
  try {
    storage ??= window.sessionStorage;
    if (JSON.parse(storage.getItem(key))?.id === id) storage.removeItem(key);
  } catch {
    // Storage may be disabled in the browser.
  }
}
