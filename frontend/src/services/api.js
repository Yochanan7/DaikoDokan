const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/+$/, "");
let csrfToken;
let csrfRequest;

export const sessionEvents = new EventTarget();

async function fetchJson(endpoint, { headers, signal, ...options } = {}) {
  const deadline = AbortSignal.timeout(20000);
  const response = await fetch(`${API_BASE_URL}/${endpoint.replace(/^\/+/, "")}`, {
    credentials: "same-origin",
    ...options,
    signal: signal ? AbortSignal.any([signal, deadline]) : deadline,
    redirect: "error",
    headers: { Accept: "application/json", ...headers },
  });
  if (response.status === 204) return null;

  let data = null;
  try {
    data = await response.json();
  } catch {
    deadline.throwIfAborted();
    // Django can return an HTML error page when middleware blocks a request.
  }
  if (!response.ok) {
    throw Object.assign(new Error(`API request failed: ${response.status}`), {
      status: response.status,
      data,
    });
  }
  if (data === null) throw new Error("The server did not return a valid response.");
  return data;
}

async function getCsrfToken() {
  if (csrfToken) return csrfToken;
  // Share bootstrap requests so parallel writes use the same cookie and token.
  csrfRequest ??= fetchJson("auth/csrf/")
    .then((data) => {
      if (!data.csrfToken) throw new Error("Could not prepare a secure request.");
      csrfToken = data.csrfToken;
      return csrfToken;
    })
    .finally(() => { csrfRequest = undefined; });
  return csrfRequest;
}

export async function apiRequest(endpoint, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const unsafe = !["GET", "HEAD", "OPTIONS"].includes(method);
  const { json, csrf = true, ...request } = options;

  try {
    const data = await fetchJson(endpoint, {
      ...request,
      ...(json === undefined ? {} : { body: JSON.stringify(json) }),
      headers: {
        ...request.headers,
        ...(json === undefined ? {} : { "Content-Type": "application/json" }),
        ...(unsafe && csrf ? { "X-CSRFToken": await getCsrfToken() } : {}),
      },
    });
    if (endpoint.startsWith("auth/") && data?.csrfToken) csrfToken = data.csrfToken;
    return data;
  } catch (error) {
    if (unsafe && csrf && error.status === 403) csrfToken = undefined;
    // DRF can use 403 for either an expired session or a valid permission denial.
    if (request.credentials !== "omit" && !/^\/?auth\//.test(endpoint) && [401, 403].includes(error.status)) {
      sessionEvents.dispatchEvent(new Event("check"));
    }
    throw error;
  }
}

const fieldLabels = {
  username: "Username", email: "Email", password1: "Password", password2: "Confirm password",
  quantity: "Quantity", shop: "Shop", items: "", non_field_errors: "",
};

function messages(value) {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.flatMap(messages);
  if (!value || typeof value !== "object") return [];
  if (typeof value.message === "string") return [value.message];
  return Object.entries(value).flatMap(([field, errors]) => {
    const label = fieldLabels[field] ?? field.replaceAll("_", " ");
    return messages(errors).map((message) => label ? `${label}: ${message}` : message);
  });
}

export function errorMessage(error) {
  if (typeof error === "string") return error;
  if (error.name === "TimeoutError") return "The server took too long. Check the result before retrying.";
  if (error.status >= 500) return "The server is unavailable. Try again shortly.";
  const detail = error.data?.errors ?? error.data?.error ?? error.data?.detail ?? error.data;
  return messages(detail).join(" ") || (
    error.status === 403 ? "The request was blocked. Check your access and try again."
      : error.status ? "The request could not be completed." : "Could not reach the server. Please try again."
  );
}
