import { FormEvent, useState } from "react";
import { get, patch, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Badge, Field, fmtDate, PageHeader, Spinner, useQuery, Empty } from "../components/ui";

export default function Profile() {
  const { user, setUser, reload } = useAuth();
  const [name, setName] = useState(user?.full_name ?? ""); const [uni, setUni] = useState(user?.university ?? "");
  const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const [cur, setCur] = useState(""); const [nw, setNw] = useState(""); const [pm, setPm] = useState(""); const [pe, setPe] = useState("");
  const hist = useQuery(() => get<any>("/api/dashboard"), []);
  if (!user) return null;
  const save = async (e: FormEvent) => { e.preventDefault(); setMsg(""); setErr(""); try { setUser(await patch("/api/auth/me", { full_name: name, university: uni })); setMsg("Profile saved."); } catch (x) { setErr((x as Error).message); } };
  const chg = async (e: FormEvent) => { e.preventDefault(); setPm(""); setPe(""); try { await post("/api/auth/change-password", { current_password: cur, new_password: nw }); setCur(""); setNw(""); setPm("Password changed. Other devices have been signed out."); } catch (x) { setPe((x as Error).message); } };
  const resend = async () => { try { await post("/api/auth/resend-verification", { email: user.email }); setMsg("If your email is unverified, a new link has been sent."); await reload(); } catch (x) { setErr((x as Error).message); } };
  return (
    <div className="space-y-5">
      <PageHeader title="Profile" subtitle={<>{user.email} {user.email_verified ? <Badge tone="green">Verified</Badge> : <Badge tone="amber">Not verified</Badge>} · member since {fmtDate(user.created_at)}</>} />
      {!user.email_verified && <div className="card border-amber-200 bg-amber-50 text-sm">Your email is not verified, so your free trial has not started. <button className="font-semibold underline" onClick={resend}>Resend verification email</button></div>}
      {(msg || err) && <div role={err ? "alert" : "status"} className={`rounded-lg p-2 text-sm ${err ? "bg-red-50 text-red-700" : "bg-teal-50 text-teal-800"}`}>{err || msg}</div>}
      <div className="grid gap-4 md:grid-cols-2">
        <form className="card space-y-3" onSubmit={save}><h2>Details</h2>
          <Field label="Full name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} /></Field>
          <Field label="University"><input className="input" value={uni} onChange={(e) => setUni(e.target.value)} /></Field>
          <button className="btn-primary">Save</button></form>
        <form className="card space-y-3" onSubmit={chg}><h2>Change password</h2>
          <Field label="Current password"><input type="password" autoComplete="current-password" className="input" value={cur} onChange={(e) => setCur(e.target.value)} required /></Field>
          <Field label="New password" hint="At least 10 characters"><input type="password" autoComplete="new-password" className="input" value={nw} onChange={(e) => setNw(e.target.value)} required minLength={10} /></Field>
          <button className="btn-primary">Change password</button>
          {pm && <p role="status" className="text-sm text-teal-700">{pm}</p>}{pe && <p role="alert" className="text-sm text-red-700">{pe}</p>}</form>
      </div>
      <section className="card"><h2 className="mb-2">Learning history</h2>
        {hist.loading ? <Spinner /> : hist.data?.recent_topics?.length ? <ul className="divide-y divide-slate-100 text-sm">{hist.data.recent_topics.map((t: any) => <li key={t.slug} className="py-2">{t.title} {t.completed && <Badge tone="green">Done</Badge>}</li>)}</ul> : <Empty>No learning history yet.</Empty>}</section>
    </div>
  );
}
