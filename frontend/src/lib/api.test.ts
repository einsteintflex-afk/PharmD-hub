import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, onAuthEvent, setToken } from "./api";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
afterEach(() => { vi.restoreAllMocks(); setToken(null); });

describe("api client", () => {
  it("sends the bearer token and a device id, never the token in the URL", async () => {
    setToken("tok"); const f = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, { ok: 1 }));
    await api("/api/x"); const [url, init] = f.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/x"); const h = init.headers as Record<string, string>; expect(h.Authorization).toBe("Bearer tok"); expect(h["X-Device-Id"]).toBeTruthy();
  });
  it("turns a 402 into a typed error and emits a subscription_required event", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(402, { detail: { code: "subscription_required", state: "trial_expired", message: "Locked" } }));
    const ev = vi.fn(); const off = onAuthEvent(ev);
    await expect(api("/api/topics/a")).rejects.toMatchObject({ status: 402, state: "trial_expired" }); expect(ev).toHaveBeenCalledWith({ type: "subscription_required", state: "trial_expired" }); off();
  });
  it("refreshes once on 401 then retries the request", async () => {
    const f = vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(json(401, { detail: "expired" }))
      .mockResolvedValueOnce(json(200, { access_token: "new" }))
      .mockResolvedValueOnce(json(200, { data: 1 }));
    expect(await api("/api/me")).toEqual({ data: 1 }); expect(f).toHaveBeenCalledTimes(3); expect(String(f.mock.calls[1][0])).toContain("/api/auth/refresh");
  });
  it("emits signed_out when refresh fails", async () => {
    await new Promise((r) => setTimeout(r, 5)); // let the module's memoised refresh from the previous test settle
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(401, {})).mockResolvedValueOnce(json(401, {}));
    const ev = vi.fn(); const off = onAuthEvent(ev); await expect(api("/api/me")).rejects.toBeInstanceOf(ApiError); expect(ev).toHaveBeenCalledWith({ type: "signed_out" }); off();
  });
  it("maps network failure to status 0 and hides server internals on 5xx", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("fail"));
    await expect(api("/api/a")).rejects.toMatchObject({ status: 0 });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(500, { detail: "Traceback: secret" }));
    await expect(api("/api/a")).rejects.toThrow(/Something went wrong/);
  });
  it("shows a friendly message on 429", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(429, { detail: "rate" })); await expect(api("/api/a")).rejects.toThrow(/Too many attempts/);
  });
});
