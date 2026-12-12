import { describe, it, expect, vi, afterEach } from "vitest";
import { apiRequest } from "./api";

// Restore the real Fetch API after every test.
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("API communication", () => {
  // Verify successful JSON responses are returned correctly.
  it("returns JSON data for a successful request", async () => {
    const data = { total_sales: "5000.00" };

    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => data,
    });

    vi.stubGlobal("fetch", mockFetch);

    const result = await apiRequest("/example/");

    expect(result).toEqual(data);
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/example/",
      expect.objectContaining({
        headers: { Accept: "application/json" },
      })
    );
  });

  // Handle successful responses without a response body.
  it("returns null for a 204 response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      status: 204,
    }));

    expect(await apiRequest("/example/")).toBeNull();
  });

  // Ensure authentication failures are not treated as valid data.
  it("rejects unauthorized requests", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
    }));

    await expect(apiRequest("/example/"))
      .rejects.toMatchObject({ status: 401 });
  });

  // Ensure server failures are reported to the application.
  it("rejects server errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
    }));

    await expect(apiRequest("/example/"))
      .rejects.toMatchObject({ status: 500 });
  });

  // Handle unavailable network connections.
  it("rejects network failures", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(
      new Error("Network unavailable")
    ));

    await expect(apiRequest("/example/"))
      .rejects.toThrow("Network unavailable");
  });
});
describe("session requests", () => {
  const response = (data, status = 200) => ({
    ok: status >= 200 && status < 300, status, json: async () => data,
  });

  it("restores a session, rotates CSRF after login and logout, and surfaces expiry", async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(response({ username: "owner", canAccessBusiness: true }))
      .mockResolvedValueOnce(response({ csrfToken: "initial" }))
      .mockResolvedValueOnce(response({ csrfToken: "signed-in" }))
      .mockResolvedValueOnce(response({ username: "owner", canAccessBusiness: true }))
      .mockResolvedValueOnce(response({ csrfToken: "signed-out" }))
      .mockResolvedValueOnce(response({ error: "Please sign in." }, 401))
      .mockResolvedValueOnce(response({ message: "Registration successful." }, 201));

    vi.stubGlobal("fetch", fetch);
    const { currentUser, signIn, signOut, register } = await import("../auth/session");

    expect(await currentUser()).toEqual({ username: "owner", canAccessBusiness: true });
    expect(await signIn({ username: "owner", password: "example" })).toMatchObject({ username: "owner" });
    expect(fetch.mock.calls[1][0]).toBe("/api/auth/csrf/");
    expect(fetch.mock.calls[2][1]).toMatchObject({
      credentials: "same-origin", method: "POST", headers: {
        "X-CSRFToken": "initial", "Content-Type": "application/json",
      },
    });
    await signOut();
    expect(fetch.mock.calls[4][1].headers["X-CSRFToken"]).toBe("signed-in");
    expect(await currentUser()).toBeNull();
    await register({ username: "new-owner", email: "owner@example.test", password1: "one", password2: "one" });
    expect(fetch.mock.calls[6][1].headers["X-CSRFToken"]).toBe("signed-out");
    expect(JSON.parse(fetch.mock.calls[6][1].body).username).toBe("new-owner");
  });

  it("preserves validation errors and requests a session check on a business 403", async () => {
    const { errorMessage, sessionEvents } = await import("./api");
    const event = vi.fn();
    sessionEvents.addEventListener("check", event, { once: true });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(response({
      errors: { password2: [{ message: "Passwords do not match." }] },
    }, 400)).mockResolvedValueOnce(response({ detail: "Permission denied." }, 403)));

    await apiRequest("auth/register/").catch((error) => {
      expect(errorMessage(error)).toBe("Confirm password: Passwords do not match.");
    });
    await expect(apiRequest("inventory/")).rejects.toMatchObject({ status: 403 });
    expect(event).toHaveBeenCalledOnce();
  });
});

it("combines a request deadline with caller cancellation", async () => {
  const timer = vi.spyOn(AbortSignal, "timeout");
  const controller = new AbortController();
  const mock = vi.fn().mockResolvedValue({ ok: true, status: 204 });
  vi.stubGlobal("fetch", mock);
  try {
    await apiRequest("sales/", { signal: controller.signal });
    const { signal, redirect } = mock.mock.calls[0][1];
    expect(timer).toHaveBeenCalledWith(20000);
    expect(redirect).toBe("error");
    expect(signal.aborted).toBe(false);
    controller.abort();
    expect(signal.aborted).toBe(true);
  } finally {
    timer.mockRestore();
  }
});
