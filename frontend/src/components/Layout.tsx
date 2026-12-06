import { FormEvent, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { fmtDuration, STATE_LABEL, useCountdown } from "./ui";
import { get } from "../lib/api";

const NAV = [
  { to: "/", label: "Dashboard", icon: "🏠", end: true },
  { to: "/rotations", label: "Rotations", icon: "🩺" },
  { to: "/exams", label: "Exams", icon: "📝" },
  { to: "/calculators", label: "Calculators", icon: "🧮" },
  { to: "/interactions", label: "Interactions", icon: "⚠️" },
  { to: "/drugs", label: "Drug library", icon: "💊" },
  { to: "/guidelines", label: "Guidelines", icon: "📚" },
  { to: "/news", label: "News", icon: "📰" },
  { to: "/offline", label: "Offline", icon: "⬇️" },
  { to: "/subscription", label: "Subscription", icon: "💳" },
];
const MOBILE = ["/", "/rotations", "/exams", "/calculators", "/subscription"];

function useOnline() {
  const [on, setOn] = useState(navigator.onLine);
  useEffect(() => {
    const a = () => setOn(true), b = () => setOn(false);
    window.addEventListener("online", a); window.addEventListener("offline", b);
    return () => { window.removeEventListener("online", a); window.removeEventListener("offline", b); };
  }, []);
  return on;
}

export function StatusBanner() {
  const { user } = useAuth();
  const s = user?.subscription;
  const left = useCountdown(s?.state === "trial_active" ? s.seconds_remaining : null);
  if (!s || s.is_admin) return null;
  if (s.email_unverified) return <div role="status" className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-900">Verify your e-mail address to start your free trial — check your inbox. <Link className="underline" to="/profile">Resend</Link></div>;
  if (s.state === "trial_active") return <div role="status" data-testid="trial-banner" className="bg-teal-50 px-4 py-2 text-center text-sm text-teal-900">Free trial: <b>{fmtDuration(left)}</b> remaining · full access. <Link className="font-semibold underline" to="/subscription">Subscribe</Link></div>;
  if (!s.has_access) return <div role="status" className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-900">{STATE_LABEL[s.state]} — premium content is locked. <Link className="font-semibold underline" to="/subscription">{s.state === "suspended" ? "Contact support" : "Subscribe / renew"}</Link></div>;
  return null;
}

export default function Layout() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const online = useOnline();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [ann, setAnn] = useState<{ id: string; title: string; body: string; level: string }[]>([]);
  useEffect(() => { if (navigator.onLine) get("/api/announcements").then(setAnn).catch(() => {}); }, []);
  const submit = (e: FormEvent) => { e.preventDefault(); if (q.trim().length >= 2) { nav(`/search?q=${encodeURIComponent(q.trim())}`); setOpen(false); } };
  const items = user?.role === "admin" ? [...NAV, { to: "/admin", label: "Admin", icon: "🛠️" }] : NAV;

  return (
    <div className="min-h-screen lg:flex">
      <aside className="hidden w-64 shrink-0 flex-col bg-navy-800 p-4 text-white lg:flex lg:sticky lg:top-0 lg:h-screen">
        <Link to="/" className="mb-6 flex items-center gap-2 px-2 text-lg font-bold"><span className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-500">℞</span>PharmD Hub</Link>
        <nav aria-label="Main" className="flex-1 space-y-1 overflow-y-auto">
          {items.map((n) => <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium ${isActive ? "bg-teal-500 text-white" : "text-navy-100 hover:bg-navy-700"}`}><span aria-hidden>{n.icon}</span>{n.label}</NavLink>)}
        </nav>
        <div className="mt-4 border-t border-navy-600 pt-3 text-sm">
          <Link to="/profile" className="block truncate font-medium hover:underline">{user?.full_name}</Link>
          <Link to="/support" className="mt-1 block text-navy-200 hover:underline">Support</Link>
          <button onClick={() => void logout().then(() => nav("/login"))} className="mt-2 w-full rounded-lg bg-navy-700 px-3 py-2 text-left hover:bg-navy-600">Sign out</button>
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-30 flex items-center gap-2 bg-navy-800 px-3 py-2 text-white lg:bg-white lg:text-slate-800 lg:shadow-sm">
          <button aria-label="Open menu" aria-expanded={open} className="rounded-lg p-2 text-xl lg:hidden" onClick={() => setOpen(!open)}>☰</button>
          <Link to="/" className="font-bold lg:hidden">PharmD Hub</Link>
          <form onSubmit={submit} role="search" className="ml-auto flex w-full max-w-md items-center">
            <input aria-label="Search topics, drugs, guidelines, questions" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search topics, drugs, guidelines…" className="input !min-h-[38px] bg-white text-slate-800" />
          </form>
        </header>
        {open && (
          <div className="fixed inset-0 z-40 bg-black/40 lg:hidden" onClick={() => setOpen(false)}>
            <nav aria-label="Mobile menu" className="h-full w-72 overflow-y-auto bg-navy-800 p-4 text-white" onClick={(e) => e.stopPropagation()}>
              {items.map((n) => <NavLink key={n.to} to={n.to} end={n.end} onClick={() => setOpen(false)} className={({ isActive }) => `mb-1 flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium ${isActive ? "bg-teal-500" : "hover:bg-navy-700"}`}><span aria-hidden>{n.icon}</span>{n.label}</NavLink>)}
              <Link to="/profile" onClick={() => setOpen(false)} className="mt-4 block rounded-xl px-3 py-3 hover:bg-navy-700">Profile</Link>
              <Link to="/support" onClick={() => setOpen(false)} className="block rounded-xl px-3 py-3 hover:bg-navy-700">Support</Link>
              <button onClick={() => void logout().then(() => nav("/login"))} className="mt-2 w-full rounded-xl bg-navy-700 px-3 py-3 text-left">Sign out</button>
            </nav>
          </div>
        )}
        {!online && <div role="status" data-testid="offline-banner" className="bg-slate-800 px-4 py-2 text-center text-sm text-white">You are offline. Downloaded material in <Link className="underline" to="/offline">Offline</Link> is still available; progress will sync when you reconnect.</div>}
        <StatusBanner />
        {ann.map((a) => <div key={a.id} className={`px-4 py-2 text-center text-sm ${a.level === "warning" ? "bg-amber-50 text-amber-900" : a.level === "success" ? "bg-green-50 text-green-900" : "bg-navy-50 text-navy-800"}`}><b>{a.title}:</b> {a.body}</div>)}
        <main id="main" className="mx-auto max-w-6xl p-4 pb-24 sm:p-6 lg:pb-8"><Outlet /></main>
        <nav aria-label="Primary mobile" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] lg:hidden">
          {NAV.filter((n) => MOBILE.includes(n.to)).map((n) => <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => `flex flex-1 flex-col items-center py-2 text-[11px] font-medium ${isActive ? "text-teal-600" : "text-slate-500"}`}><span className="text-lg" aria-hidden>{n.icon}</span>{n.label}</NavLink>)}
        </nav>
      </div>
    </div>
  );
}
