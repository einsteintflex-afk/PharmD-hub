import { FormEvent, useState } from "react";
import { get, post } from "../lib/api";
import { Badge, Empty, ErrorBox, Field, fmtDateTime, PageHeader, Spinner, useQuery } from "../components/ui";

export default function Support() {
  const { data, error, loading, reload } = useQuery(() => get<any[]>("/api/support"), []);
  const [subject, setSubject] = useState(""); const [message, setMessage] = useState(""); const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const send = async (e: FormEvent) => { e.preventDefault(); setErr(""); setMsg(""); try { await post("/api/support", { subject, message }); setSubject(""); setMessage(""); setMsg("Message sent. We will reply here."); reload(); } catch (x) { setErr((x as Error).message); } };
  return (
    <div className="space-y-5">
      <PageHeader title="Support" subtitle="Available even when your access has expired: payment, account and content questions." />
      <form className="card max-w-2xl space-y-3" onSubmit={send}>
        <Field label="Subject"><input className="input" value={subject} onChange={(e) => setSubject(e.target.value)} required minLength={3} maxLength={200} /></Field>
        <Field label="Message" hint="Include your payment reference if it is about a payment. Never send your password."><textarea className="input min-h-[120px]" value={message} onChange={(e) => setMessage(e.target.value)} required minLength={5} maxLength={4000} /></Field>
        <button className="btn-primary">Send</button>
        {msg && <p role="status" className="text-sm text-teal-700">{msg}</p>}{err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      </form>
      <section><h2 className="mb-2">Your tickets</h2>
        {loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : !data!.length ? <Empty>No tickets yet.</Empty> :
          <ul className="space-y-3">{data!.map((t) => <li key={t.id} className="card"><div className="flex justify-between"><b>{t.subject}</b><Badge tone={t.status === "closed" ? "green" : "amber"}>{t.status}</Badge></div><p className="mt-1 whitespace-pre-line text-sm">{t.message}</p><p className="text-xs text-slate-500">{fmtDateTime(t.created_at)}</p>{t.admin_reply && <p className="mt-2 rounded-lg bg-teal-50 p-2 text-sm"><b>Reply:</b> {t.admin_reply}</p>}</li>)}</ul>}</section>
    </div>
  );
}
