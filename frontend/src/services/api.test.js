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