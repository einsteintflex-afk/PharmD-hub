export class ApiError extends Error {
  status: number;
  code?: string;
  state?: string;
  fields?: { field: string; message: string }[];
  constructor(status: number, message: string, extra: Partial<ApiError> = {}) {
    super(message);
    this.status = status;
    Object.assign(this, extra);
  }
}

let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;
export const setToken = (t: string | null) => { accessToken = t; };
export const getToken = () => accessToken;

const subscribers = new Set<(e: { type: "subscription_required" | "signed_out"; state?: string }) => void>();
export const onAuthEvent = (fn: (e: { type: "subscription_required" | "signed_out"; state?: string }) => void) => { subscribers.add(fn); return () => { subscribers.delete(fn); }; };
const emit = (e: { type: "subscription_required" | "signed_out"; state?: string }) => subscribers.forEach((f) => f(e));

function deviceId(): string {
  let d = localStorage.getItem("pharmd_device");
  if (!d) {
    d = (crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36));
    localStorage.setItem("pharmd_device", d);
  }
  return d;
}

let networkFailed = false;
/** True when the last refresh attempt failed because the network was unreachable (as opposed to the session being rejected). */
export const refreshNetworkFailed = () => networkFailed;

export async function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        networkFailed = false;
        const r = await fetch("/api/auth/refresh", { method: "POST", credentials: "same-origin" });
        if (!r.ok) { setToken(null); return false; }
        const j = await r.json();
        setToken(j.access_token);
        return true;
      } catch { networkFailed = true; return false; } finally { setTimeout(() => { refreshing = null; }, 0); }
    })();
  }
  return refreshing;
}

type Opts = { method?: string; body?: unknown; form?: FormData; raw?: boolean; noRetry?: boolean };

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const headers: Record<string, string> = { "X-Device-Id": deviceId() };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  let res: Response;
  try {
    res = await fetch(path, { method: opts.method ?? (body ? "POST" : "GET"), headers, body, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "You appear to be offline or the server is unreachable.");
  }
  if (res.status === 401 && !opts.noRetry && !path.startsWith("/api/auth/login") && !path.startsWith("/api/auth/refresh")) {
    if (await refreshSession()) return api<T>(path, { ...opts, noRetry: true });
    emit({ type: "signed_out" });
  }
  if (!res.ok) {
    let j: any = {};
    try { j = await res.json(); } catch { /* non-JSON error body */ }
    const d = j.detail;
    if (res.status === 402) {
      const state = typeof d === "object" ? d?.state : undefined;
      emit({ type: "subscription_required", state });
      throw new ApiError(402, (typeof d === "object" ? d?.message : d) || "Subscription required", { code: "subscription_required", state });
    }
    const msg = typeof d === "string" ? d : j.errors?.map((e: any) => `${e.field ? e.field + ": " : ""}${e.message}`).join("; ") || `Request failed (${res.status})`;
    throw new ApiError(res.status, res.status === 429 ? "Too many attempts. Please wait a moment and try again." : res.status >= 500 ? "Something went wrong on our side. Please try again." : msg, { fields: j.errors });
  }
  if (opts.raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("json") ? res.json() : res.blob()) as Promise<T>;
}

export const get = <T = any>(p: string) => api<T>(p);
export const post = <T = any>(p: string, body?: unknown) => api<T>(p, { method: "POST", body: body ?? {} });
export const put = <T = any>(p: string, body?: unknown) => api<T>(p, { method: "PUT", body: body ?? {} });
export const patch = <T = any>(p: string, body?: unknown) => api<T>(p, { method: "PATCH", body: body ?? {} });
export const del = <T = any>(p: string) => api<T>(p, { method: "DELETE" });

export async function downloadFile(path: string, filename: string) {
  const blob = await api<Blob>(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
export async function openPdfPreview(path: string) {
  const blob = await api<Blob>(path);
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
