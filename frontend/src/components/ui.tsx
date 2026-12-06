import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../lib/api";

export function useQuery<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const run = useCallback(async () => {
    const id = ++seq.current;
    setLoading(true); setError(null);
    try { const d = await fn(); if (id === seq.current) setData(d); }
    catch (e) { if (id === seq.current) setError(e instanceof ApiError ? e : new ApiError(0, String(e))); }
    finally { if (id === seq.current) setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { void run(); }, [run]);
  return { data, error, loading, reload: run, setData };
}

export const Spinner = ({ label = "Loading…" }: { label?: string }) => (
  <div role="status" aria-live="polite" className="flex items-center gap-3 p-6 text-slate-500">
    <span className="h-5 w-5 animate-spin rounded-full border-2 border-teal-500 border-t-transparent" />{label}
  </div>
);

export function ErrorBox({ error, onRetry }: { error: ApiError | Error | string | null; onRetry?: () => void }) {
  if (!error) return null;
  const e = error as ApiError;
  if (e.status === 402) return <Paywall state={e.state} />;
  const msg = typeof error === "string" ? error : error.message;
  return (
    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <p>{msg}</p>
      {onRetry && <button className="btn-ghost mt-3" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export const STATE_LABEL: Record<string, string> = {
  trial_active: "Free trial active", trial_expired: "Trial expired", paid_active: "Subscription active", paid_expired: "Subscription expired",
  payment_pending: "Payment pending", payment_failed: "Payment failed", suspended: "Account suspended",
};

export function Paywall({ state }: { state?: string }) {
  const msg: Record<string, string> = {
    trial_expired: "Your 5-day free trial has ended. Subscribe to continue with full access.",
    paid_expired: "Your subscription has expired. Renew to regain full access.",
    payment_pending: "We are waiting for confirmation of your payment. Access will unlock automatically once Paystack confirms it.",
    payment_failed: "Your last payment did not succeed. Please try again.",
    suspended: "Your account is suspended. Please contact support.",
  };
  return (
    <div role="alert" data-testid="paywall" className="card border-amber-200 bg-amber-50 text-center">
      <div className="mx-auto mb-2 flex h-12 w-12 items-center justify-center rounded-full bg-amber-100 text-2xl">🔒</div>
      <h2>Premium content is locked</h2>
      <p className="mt-1 text-sm text-slate-600">{msg[state ?? ""] ?? "An active trial or subscription is required for this content."}</p>
      <div className="mt-4 flex flex-wrap justify-center gap-2">
        {state === "suspended" ? <Link className="btn-primary" to="/support">Contact support</Link> : <Link className="btn-teal" to="/subscription">View subscription · GH₵79.90 / 30 days</Link>}
        <Link className="btn-ghost" to="/support">Account support</Link>
      </div>
    </div>
  );
}

export const PageHeader = ({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) => (
  <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
    <div><h1>{title}</h1>{subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}</div>
    {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
  </div>
);

export const Badge = ({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "teal" | "navy" | "amber" | "red" | "green" }) => {
  const t = { slate: "bg-slate-100 text-slate-700", teal: "bg-teal-50 text-teal-700", navy: "bg-navy-50 text-navy-700", amber: "bg-amber-100 text-amber-800", red: "bg-red-100 text-red-700", green: "bg-green-100 text-green-700" }[tone];
  return <span className={`badge ${t}`}>{children}</span>;
};

export function Field({ label, children, hint, error }: { label: string; children: ReactNode; hint?: string; error?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>{children}
      {hint && !error && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
      {error && <span role="alert" className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">{children}</div>;

export function useCountdown(seconds: number | null | undefined) {
  const [left, setLeft] = useState(seconds ?? 0);
  useEffect(() => {
    setLeft(seconds ?? 0);
    if (!seconds) return;
    const end = Date.now() + seconds * 1000;
    const t = setInterval(() => setLeft(Math.max(0, Math.round((end - Date.now()) / 1000))), 1000);
    return () => clearInterval(t);
  }, [seconds]);
  return left;
}
export const fmtDuration = (s: number) => {
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return d > 0 ? `${d}d ${h}h ${m}m` : h > 0 ? `${h}h ${m}m ${sec}s` : `${m}m ${sec}s`;
};
export const fmtDate = (d?: string | null) => (d ? new Date(d).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—");
export const fmtDateTime = (d?: string | null) => (d ? new Date(d).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—");
export const ghs = (pesewas: number) => `GH₵${(pesewas / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
export const statusTone = (s: string): "green" | "amber" | "red" | "slate" => (s === "success" ? "green" : s === "pending" ? "amber" : s === "failed" || s === "flagged" ? "red" : "slate");
