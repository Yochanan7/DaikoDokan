import { apiRequest } from "../services/api";

export async function currentUser(signal) {
  try {
    return await apiRequest("auth/me/", { signal });
  } catch (error) {
    if (error.status === 401) return null;
    throw error;
  }
}

export async function signIn(credentials) {
  await apiRequest("auth/login/", { method: "POST", json: credentials });
  return currentUser();
}

export function register(fields) {
  return apiRequest("auth/register/", { method: "POST", json: fields });
}

export function signOut() {
  return apiRequest("auth/logout/", { method: "POST" });
}
