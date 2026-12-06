import { FormEvent, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { get, patch, post, put } from "../../lib/api";
import { Badge, Empty, ErrorBox, Field, fmtDate, fmtDateTime, ghs, Msg, PageHeader, Section, Spinner, statusTone, Table, useAction, useQuery } from "./common";
import { Topics, Questions, Drugs, InteractionsAdmin, GuidelinesAdmin, NewsAdmin } from "./AdminContent";

const NAV: [string, string][] = [["", "Overview"], ["users", "Users"], ["payments", "Payments"], ["topics", "Topics"], ["questions", "Questions"], ["drugs", "Drugs"], ["interactions", "Interactions"], ["guidelines", "Guidelines"], ["news", "News"], ["announcements", "Announcements"], ["support", "Support"], ["analytics", "Analytics"], ["audit", "Audit log"]];

function Overview() {
  const s = useQuery(() => get<any>("/api/admin/stats"), []);
  if (s.loading) return <Spinner />; if (s.error) return <ErrorBox error={s.error} onRetry={s.reload} />;
  const d = s.data; const tiles: [string, any][] = [["Students", d.students], ["On free trial", d.trial_users], ["Active subscribers", d.active_subscribers], ["Expired", d.expired_subscriptions], ["Revenue (verified)", d.revenue_display], ["Successful payments", d.payments.successful], ["Failed / abandoned", d.payments.failed], ["Pending", d.payments.pending], ["Flagged", d.payments.flagged], ["Published topics", d.topics_published], ["Questions", d.questions], ["Exam attempts", d.exam_attempts], ["PDF downloads", d.downloads]];
  return <div><PageHeader title="Overview" subtitle="Live figures from the database. Revenue counts only payments verified with Paystack." /><div className="grid grid-cols-2 gap-3 md:grid-cols-4">{tiles.map(([l, v]) => <div key={l} className="card text-center"><div className="text-2xl font-bold text-navy-800">{v}</div><div className="text-xs text-slate-500">{l}</div></div>)}</div><div className="mt-5"><Invite /></div></div>;
}

function Invite() {
  const [email, setEmail] = useState(""); const a = useAction();
  return <Section title="Invite an administrator"><form className="flex flex-wrap items-end gap-2" onSubmit={async (e: FormEvent) => { e.preventDefault(); if (await a.run(() => post("/api/admin/invitations", { email }), "Invitation sent (valid 3 days).")) setEmail(""); }}><Field label="Email"><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field><button className="btn-primary" disabled={a.busy}>Send invitation</button></form><div className="mt-2"><Msg ok={a.ok} err={a.err} /></div></Section>;
}

function Users() {
  const [q, setQ] = useState(""); const [sel, setSel] = useState<string | null>(null);
  const { data, error, loading, reload } = useQuery(() => get<any>(`/api/admin/users?${q ? `q=${encodeURIComponent(q)}` : ""}`), [q]);
  return <div className="space-y-4"><PageHeader title="Users" /><input className="input max-w-sm" aria-label="Search users" placeholder="Search name or email…" value={q} onChange={(e) => setQ(e.target.value)} />
    {loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : <Table head={["Name", "Email", "Role", "State", "Joined", ""]}>{data.items.map((u: any) => <tr key={u.id}><td>{u.full_name}</td><td>{u.email}{!u.email_verified && <Badge tone="amber">unverified</Badge>}</td><td>{u.role}</td><td><Badge tone={u.status === "suspended" ? "red" : u.subscription.has_access ? "green" : "slate"}>{u.status === "suspended" ? "suspended" : u.subscription.state}</Badge></td><td>{fmtDate(u.created_at)}</td><td><button className="underline" onClick={() => setSel(u.id)}>Manage</button></td></tr>)}</Table>}
    {sel && <UserDetail id={sel} onClose={() => { setSel(null); reload(); }} />}</div>;
}
function UserDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { data: u, loading, error, reload } = useQuery(() => get<any>(`/api/admin/users/${id}`), [id]); const a = useAction(); const [days, setDays] = useState("30"); const [reason, setReason] = useState("");
  if (loading) return <Spinner />; if (error) return <ErrorBox error={error} onRetry={reload} />;
  return <Section title={u.full_name} actions={<button className="btn-ghost" onClick={onClose}>Close</button>}>
    <dl className="grid gap-1 text-sm sm:grid-cols-2"><div>Email: {u.email}</div><div>Status: {u.status} {u.suspension_reason && `(${u.suspension_reason})`}</div><div>Trial: {fmtDateTime(u.trial.started_at)} → {fmtDateTime(u.trial.expires_at)}</div><div>Access state: {u.subscription.state}</div><div>Topics studied/completed: {u.progress.topics_studied}/{u.progress.topics_completed}</div><div>Exams: {u.progress.exams} (avg {u.progress.avg_percent ?? "—"}%)</div>{u.trial.denied_reason && <div className="sm:col-span-2 text-amber-800">Trial denied: {u.trial.denied_reason}</div>}</dl>
    <h3 className="mt-3">Payments</h3>{u.payments.length ? <ul className="text-sm">{u.payments.map((p: any) => <li key={p.reference}><span className="font-mono text-xs">{p.reference}</span> {ghs(p.amount)} <Badge tone={statusTone(p.status)}>{p.status}</Badge></li>)}</ul> : <p className="text-sm text-slate-500">None.</p>}
    <div className="mt-3 flex flex-wrap items-end gap-2">{u.role === "student" && (u.status === "active" ? <><Field label="Suspension reason"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></Field><button className="btn-danger" disabled={a.busy || !reason} onClick={() => a.run(async () => { await patch(`/api/admin/users/${id}`, { status: "suspended", suspension_reason: reason }); reload(); }, "Suspended.")}>Suspend</button></> : <button className="btn-primary" onClick={() => a.run(async () => { await patch(`/api/admin/users/${id}`, { status: "active" }); reload(); }, "Reactivated.")}>Reactivate</button>)}</div>
    {u.role === "student" && <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); void a.run(async () => { await post(`/api/admin/users/${id}/grant-subscription`, { days: Number(days), reason }); reload(); }, "Subscription granted."); }}><Field label="Grant days"><input className="input w-24" type="number" min={1} max={365} value={days} onChange={(e) => setDays(e.target.value)} /></Field><Field label="Reason (audited)"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} /></Field><button className="btn-ghost">Grant manually</button></form>}
    <div className="mt-2"><Msg ok={a.ok} err={a.err} /></div></Section>;
}

function Payments() {
  const [status, setStatus] = useState(""); const [q, setQ] = useState(""); const a = useAction();
  const st = useQuery(() => get<any>("/api/admin/paystack/status"), []); const [check, setCheck] = useState<any>(null);
  const { data, error, loading, reload } = useQuery(() => get<any[]>(`/api/admin/payments?${new URLSearchParams({ ...(status ? { status } : {}), ...(q ? { q } : {}) })}`), [status, q]);
  return <div className="space-y-4"><PageHeader title="Payments" />
    <Section title="Paystack configuration" actions={<button className="btn-ghost" onClick={async () => setCheck(await get("/api/admin/paystack/status?live_check=true").catch((e) => ({ connectivity: e.message })))}>Test connectivity</button>}>
      {st.data && <dl className="grid gap-1 text-sm sm:grid-cols-2">{([["Mode", st.data.mode], ["Environment", st.data.environment], ["Secret key configured", String(st.data.secret_key_configured)], ["Key prefix matches mode", String(st.data.secret_key_prefix_ok)], ["Public key configured", String(st.data.public_key_configured)], ["Webhook secret", st.data.webhook_secret], ["Webhook URL", st.data.webhook_url], ["Callback URL", st.data.callback_url], ["Live payments verified", String(st.data.live_payments_verified)], ...(check ? [["Connectivity", check.connectivity]] : [])] as [string, string][]).map(([k, v]) => <div key={k}><dt className="inline font-semibold">{k}: </dt><dd className="inline break-all">{v}</dd></div>)}</dl>}
      {st.data?.config_problems?.length > 0 && <ul className="mt-2 list-disc pl-5 text-sm text-red-700">{st.data.config_problems.map((p: string) => <li key={p}>{p}</li>)}</ul>}
      {st.data && <p className="mt-2 text-xs text-slate-500">{st.data.note}</p>}</Section>
    <div className="flex flex-wrap gap-2"><select className="input max-w-[200px]" aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option>{["success", "pending", "failed", "abandoned", "flagged"].map((s) => <option key={s}>{s}</option>)}</select><input className="input max-w-xs" placeholder="Reference or email" aria-label="Search payments" value={q} onChange={(e) => setQ(e.target.value)} /><button className="btn-ghost" disabled={a.busy} onClick={() => a.run(async () => { const r = await post<any>("/api/admin/payments/reconcile"); reload(); return r; }, "Pending payments re-verified with Paystack.")}>Re-verify pending</button></div><Msg ok={a.ok} err={a.err} />
    {loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : !data!.length ? <Empty>No payments.</Empty> : <Table head={["Date", "Reference", "Email", "Amount", "Mode", "Status", "Gateway"]}>{data!.map((p) => <tr key={p.reference}><td>{fmtDate(p.created_at)}</td><td className="font-mono text-xs">{p.reference}</td><td>{p.email}</td><td>{ghs(p.amount)}</td><td>{p.mode}</td><td><Badge tone={statusTone(p.status)}>{p.status}</Badge></td><td className="text-xs">{p.gateway_response}</td></tr>)}</Table>}</div>;
}

function Announcements() {
  const { data, error, loading, reload } = useQuery(() => get<any[]>("/api/admin/announcements"), []); const [f, setF] = useState({ title: "", body: "", level: "info" }); const a = useAction();
  return <div className="space-y-4"><PageHeader title="Announcements" subtitle="Shown to every signed-in user." />
    <form className="card grid max-w-2xl gap-3" onSubmit={async (e) => { e.preventDefault(); if (await a.run(() => post("/api/admin/announcements", { ...f, active: true }), "Published.")) { setF({ title: "", body: "", level: "info" }); reload(); } }}>
      <Field label="Title"><input className="input" required minLength={2} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field><Field label="Message"><textarea className="input" required minLength={2} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} /></Field>
      <Field label="Level"><select className="input" value={f.level} onChange={(e) => setF({ ...f, level: e.target.value })}><option>info</option><option>warning</option><option>success</option></select></Field><button className="btn-primary w-fit">Publish</button><Msg ok={a.ok} err={a.err} /></form>
    {loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : <Table head={["Title", "Level", "Active", ""]}>{data!.map((x) => <tr key={x.id}><td>{x.title}<div className="text-xs text-slate-500">{x.body}</div></td><td>{x.level}</td><td>{x.active ? "yes" : "no"}</td><td><button className="underline" onClick={() => put(`/api/admin/announcements/${x.id}`, { title: x.title, body: x.body, level: x.level, active: !x.active }).then(reload)}>{x.active ? "Deactivate" : "Activate"}</button></td></tr>)}</Table>}</div>;
}

function Support() {
  const { data, error, loading, reload } = useQuery(() => get<any[]>("/api/admin/support"), []); const [reply, setReply] = useState<Record<string, string>>({}); const a = useAction();
  if (loading) return <Spinner />; if (error) return <ErrorBox error={error} onRetry={reload} />;
  return <div className="space-y-3"><PageHeader title="Support tickets" /><Msg ok={a.ok} err={a.err} />{!data!.length ? <Empty>No tickets.</Empty> : data!.map((t) => <div key={t.id} className="card"><div className="flex justify-between"><b>{t.subject}</b><Badge tone={t.status === "answered" ? "green" : "amber"}>{t.status}</Badge></div><p className="whitespace-pre-line text-sm">{t.message}</p><p className="text-xs text-slate-500">{fmtDateTime(t.created_at)}</p>{t.admin_reply && <p className="mt-1 rounded bg-teal-50 p-2 text-sm">Reply: {t.admin_reply}</p>}<div className="mt-2 flex gap-2"><input className="input" aria-label="Reply" placeholder="Reply…" value={reply[t.id] ?? ""} onChange={(e) => setReply({ ...reply, [t.id]: e.target.value })} /><button className="btn-primary" disabled={!reply[t.id]} onClick={() => a.run(async () => { await post(`/api/admin/support/${t.id}/reply`, { reply: reply[t.id] }); reload(); }, "Reply saved.")}>Send</button></div></div>)}</div>;
}

function Analytics() {
  const an = useQuery(() => get<any>("/api/admin/analytics"), []); const pr = useQuery(() => get<any[]>("/api/admin/progress"), []);
  if (an.loading) return <Spinner />; if (an.error) return <ErrorBox error={an.error} onRetry={an.reload} />; const d = an.data;
  return <div className="space-y-4"><PageHeader title="Usage analytics" subtitle="Real counts only; empty until students use the platform." /><div className="grid gap-4 md:grid-cols-2">
    <Section title="Most-studied topics">{d.top_topics.length ? <Table head={["Topic", "Learners"]}>{d.top_topics.map((t: any) => <tr key={t.title}><td>{t.title}</td><td>{t.views}</td></tr>)}</Table> : <Empty>No data yet.</Empty>}</Section>
    <Section title="Most-downloaded PDFs">{d.top_downloads.length ? <Table head={["File", "Downloads"]}>{d.top_downloads.map((t: any) => <tr key={t.title}><td>{t.title}</td><td>{t.downloads}</td></tr>)}</Table> : <Empty>No data yet.</Empty>}</Section>
    <Section title={`Exam performance (${d.exam_attempts} attempts${d.avg_percent != null ? `, avg ${d.avg_percent}%` : ""})`}>{d.category_accuracy.length ? <Table head={["Category", "Accuracy", "Marks"]}>{d.category_accuracy.map((c: any) => <tr key={c.category}><td>{c.category}</td><td>{c.percent}%</td><td>{c.answered}</td></tr>)}</Table> : <Empty>No exam data yet.</Empty>}</Section>
    <Section title="Student progress">{pr.data?.length ? <Table head={["Student", "Studied", "Completed"]}>{pr.data.map((p) => <tr key={p.user_id}><td>{p.full_name}<div className="text-xs text-slate-500">{p.email}</div></td><td>{p.topics_studied}</td><td>{p.topics_completed}</td></tr>)}</Table> : <Empty>No students yet.</Empty>}</Section></div></div>;
}

function Audit() {
  const [action, setAction] = useState(""); const { data, error, loading, reload } = useQuery(() => get<any[]>(`/api/admin/audit-logs?${action ? `action=${encodeURIComponent(action)}` : ""}`), [action]);
  return <div className="space-y-3"><PageHeader title="Audit log" subtitle="Security- and content-relevant actions. Append-only." /><input className="input max-w-xs" aria-label="Filter by action prefix" placeholder="Action prefix (e.g. topic., payment.)" value={action} onChange={(e) => setAction(e.target.value)} />
    {loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : <Table head={["When", "Action", "Entity", "Actor", "IP", "Detail"]}>{data!.map((l) => <tr key={l.id}><td>{fmtDateTime(l.created_at)}</td><td>{l.action}</td><td className="text-xs">{l.entity} {l.entity_id?.slice(0, 8)}</td><td className="text-xs">{l.actor_id?.slice(0, 8) ?? "system"}</td><td className="text-xs">{l.ip}</td><td className="max-w-[240px] truncate text-xs" title={JSON.stringify(l.meta)}>{l.meta ? JSON.stringify(l.meta) : ""}</td></tr>)}</Table>}</div>;
}

export default function Admin() {
  return (
    <div>
      <nav aria-label="Admin sections" className="mb-4 flex gap-1 overflow-x-auto rounded-xl bg-white p-1 shadow-sm">{NAV.map(([p, l]) => <NavLink key={p} end={p === ""} to={`/admin/${p}`} className={({ isActive }) => `whitespace-nowrap rounded-lg px-3 py-2 text-sm ${isActive ? "bg-navy-800 text-white" : "text-slate-600 hover:bg-slate-100"}`}>{l}</NavLink>)}</nav>
      <Routes><Route index element={<Overview />} /><Route path="users" element={<Users />} /><Route path="payments" element={<Payments />} /><Route path="topics" element={<Topics />} /><Route path="questions" element={<Questions />} /><Route path="drugs" element={<Drugs />} /><Route path="interactions" element={<InteractionsAdmin />} /><Route path="guidelines" element={<GuidelinesAdmin />} /><Route path="news" element={<NewsAdmin />} /><Route path="announcements" element={<Announcements />} /><Route path="support" element={<Support />} /><Route path="analytics" element={<Analytics />} /><Route path="audit" element={<Audit />} /></Routes>
    </div>
  );
}
