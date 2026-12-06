import { useState } from "react";
import { Link } from "react-router-dom";
import { downloadFile, get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Badge, Empty, ErrorBox, fmtDate, fmtDateTime, fmtDuration, ghs, PageHeader, Spinner, STATE_LABEL, statusTone, useCountdown, useQuery } from "../components/ui";

export default function Subscription() {
  const { user } = useAuth();
  const sub = useQuery(() => get<any>("/api/subscription"), []);
  const pays = useQuery(() => get<any[]>("/api/payments"), []);
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const left = useCountdown(sub.data?.access?.seconds_remaining);
  if (sub.loading) return <Spinner />;
  if (sub.error) return <ErrorBox error={sub.error} onRetry={sub.reload} />;
  const a = sub.data.access; const price = sub.data.price;
  const pay = async () => {
    setBusy(true); setErr("");
    try { const r = await post<any>("/api/payments/initialize"); window.location.href = r.authorization_url; }
    catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  const renewLabel = a.state === "paid_active" ? "Renew now (adds 30 days)" : a.state === "payment_pending" ? "Pay again" : "Subscribe";
  return (
    <div className="space-y-5">
      <PageHeader title="Subscription" subtitle="One-time payment, 30 days of full access. Nothing renews automatically." />
      <div className="grid gap-4 md:grid-cols-2">
        <section className="card" data-testid="sub-status">
          <div className="text-xs font-semibold uppercase text-slate-500">Status</div>
          <div className="mt-1 text-xl font-bold text-navy-800">{STATE_LABEL[a.state]}</div>
          <dl className="mt-3 space-y-1 text-sm">
            {a.trial_started_at && <div className="flex justify-between"><dt>Trial started</dt><dd>{fmtDateTime(a.trial_started_at)}</dd></div>}
            {a.trial_expires_at && <div className="flex justify-between"><dt>Trial ends</dt><dd>{fmtDateTime(a.trial_expires_at)}</dd></div>}
            {a.subscription_expires_at && <div className="flex justify-between"><dt>Paid access until</dt><dd>{fmtDateTime(a.subscription_expires_at)}</dd></div>}
            {a.has_access && !a.is_admin && <div className="flex justify-between"><dt>Time remaining</dt><dd className="font-semibold">{fmtDuration(left)}</dd></div>}
          </dl>
          {a.trial_denied_reason && <p className="mt-3 rounded-lg bg-amber-50 p-2 text-sm text-amber-800">{a.trial_denied_reason}</p>}
          {a.state === "payment_pending" && <p className="mt-3 rounded-lg bg-amber-50 p-2 text-sm text-amber-800">A payment is awaiting confirmation. This page checks Paystack server-side; access unlocks once confirmed.</p>}
        </section>
        <section className="card">
          <div className="text-xs font-semibold uppercase text-slate-500">Full access plan</div>
          <div className="mt-1 text-3xl font-extrabold text-navy-800">{price.display}<span className="text-base font-medium text-slate-500"> / {price.days} days</span></div>
          <ul className="mt-2 list-disc pl-5 text-sm text-slate-600"><li>All rotations, exam centres, PDFs and offline notes</li><li>Paid securely by Paystack (card or mobile money)</li><li>Renewal is your choice: early renewals stack on remaining time</li></ul>
          {user?.email_verified === false ? <p className="mt-3 text-sm text-amber-800">Verify your email before paying.</p> :
            a.is_admin ? <p className="mt-3 text-sm text-slate-500">Administrator accounts do not need a subscription.</p> :
            <button className="btn-teal mt-4 w-full" onClick={pay} disabled={busy}>{busy ? "Redirecting to Paystack…" : `${renewLabel} · ${price.display}`}</button>}
          {err && <p role="alert" className="mt-2 text-sm text-red-700">{err}</p>}
          <p className="mt-2 text-xs text-slate-500">{sub.data.mode === "live" ? "Payments are processed by Paystack." : "Payment gateway is in TEST mode: no real money moves."}</p>
        </section>
      </div>
      <section className="card"><h2 className="mb-3">Payment history</h2>
        {pays.loading ? <Spinner /> : pays.error ? <ErrorBox error={pays.error} onRetry={pays.reload} /> : !pays.data!.length ? <Empty>No payments yet.</Empty> :
          <div className="table-wrap"><table className="tbl"><thead><tr><th>Date</th><th>Reference</th><th>Amount</th><th>Status</th><th>Receipt</th></tr></thead><tbody>
            {pays.data!.map((p) => <tr key={p.reference}><td>{fmtDate(p.created_at)}</td><td className="font-mono text-xs"><Link className="underline" to={`/payment/confirm?reference=${p.reference}`}>{p.reference}</Link></td><td>{ghs(p.amount)}</td>
              <td><Badge tone={statusTone(p.status)}>{p.status}</Badge></td>
              <td>{p.status === "success" ? <button className="text-teal-700 underline" onClick={() => downloadFile(`/api/payments/${p.reference}/receipt`, `receipt-${p.receipt_number}.pdf`).catch((e) => setErr(e.message))}>PDF</button> : "—"}</td></tr>)}</tbody></table></div>}
      </section>
    </div>
  );
}
