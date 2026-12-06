import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, downloadFile, get } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ghs, fmtDateTime, Spinner } from "../components/ui";

/** The success state is shown ONLY when the backend (which re-verified with Paystack) reports status=success. URL params are never trusted. */
export default function PaymentConfirm() {
  const [sp] = useSearchParams(); const ref = sp.get("reference");
  const { reload } = useAuth();
  const [p, setP] = useState<any>(null); const [err, setErr] = useState(""); const tries = useRef(0);
  useEffect(() => {
    if (!ref) return;
    let stop = false; let timer: number;
    const poll = async () => {
      try {
        const r = await get<any>(`/api/payments/${encodeURIComponent(ref)}`); if (stop) return; setP(r); setErr("");
        if (r.status === "success") { void reload(); return; }
        if (r.status === "failed" || r.status === "flagged" || ++tries.current >= 20) return;
      } catch (e) { if (stop) return; setErr((e as ApiError).message); if (++tries.current >= 20) return; }
      timer = window.setTimeout(poll, 3000);
    };
    void poll();
    return () => { stop = true; clearTimeout(timer); };
  }, [ref, reload]);

  if (!ref) return <div className="card mx-auto max-w-lg text-center"><h1>Payment reference missing</h1><p className="mt-2 text-sm">{sp.get("error") ? "We could not read the payment reference." : ""}</p><Link className="btn-primary mt-4" to="/subscription">Back to subscription</Link></div>;
  if (!p) return err ? <div role="alert" className="card mx-auto max-w-lg text-red-700">{err}<div><Link className="btn-ghost mt-3" to="/subscription">Back</Link></div></div> : <Spinner label="Confirming your payment with Paystack…" />;
  const ok = p.status === "success", bad = p.status === "failed" || p.status === "flagged";
  return (
    <div className="card mx-auto max-w-lg text-center" data-testid="payment-result" aria-live="polite">
      <div className={`mx-auto flex h-14 w-14 items-center justify-center rounded-full text-3xl ${ok ? "bg-green-100" : bad ? "bg-red-100" : "bg-amber-100"}`}>{ok ? "✓" : bad ? "✕" : "…"}</div>
      <h1 className="mt-3">{ok ? "Payment confirmed" : p.status === "flagged" ? "Payment under review" : bad ? "Payment failed" : "Confirming payment"}</h1>
      <p className="mt-1 text-sm text-slate-600">{ok ? "Your full access is active." : p.status === "flagged" ? "The payment details did not match our records, so access was not granted. Contact support with your reference." : bad ? (p.gateway_response || "The payment was not successful. You have not been charged for access.") : "We are waiting for Paystack to confirm. This updates automatically; it is safe to leave this page."}</p>
      <dl className="mt-4 space-y-1 text-left text-sm">
        <div className="flex justify-between"><dt>Reference</dt><dd className="font-mono text-xs">{p.reference}</dd></div>
        <div className="flex justify-between"><dt>Amount</dt><dd>{ghs(p.amount)}</dd></div>
        {p.paid_at && <div className="flex justify-between"><dt>Paid</dt><dd>{fmtDateTime(p.paid_at)}</dd></div>}
        {ok && p.subscription?.subscription_expires_at && <div className="flex justify-between"><dt>Access until</dt><dd>{fmtDateTime(p.subscription.subscription_expires_at)}</dd></div>}
      </dl>
      <div className="mt-5 flex flex-wrap justify-center gap-2">
        {ok && <button className="btn-ghost" onClick={() => downloadFile(`/api/payments/${p.reference}/receipt`, `receipt-${p.receipt_number}.pdf`).catch((e) => setErr(e.message))}>Download receipt</button>}
        {ok ? <Link className="btn-teal" to="/">Go to dashboard</Link> : <Link className="btn-primary" to="/subscription">{bad ? "Try again" : "Subscription"}</Link>}
        {bad && <Link className="btn-ghost" to="/support">Contact support</Link>}
      </div>
    </div>
  );
}
