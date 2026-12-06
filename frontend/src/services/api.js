// Keep the API address configurable across environments.
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "/api";

// Provide a reusable foundation for backend communication.
export async function apiRequest(endpoint, options = {}) {
  const base = API_BASE_URL.replace(/\/+$/, "");
  const path = endpoint.replace(/^\/+/, "");

  const response = await fetch(`${base}/${path}`, {
    ...options,
    headers: {
      Accept: "application/json",
      ...options.headers,
    },
  });

  // Prevent unsuccessful responses from being treated as valid data.
  if (!response.ok) {
    const error = new Error(`API request failed: ${response.status}`);
    error.status = response.status;
    throw error;
  }

  // Handle successful responses that contain no data.
  if (response.status === 204) {
    return null;
  }

  return response.json();
}