import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { flushQueue, listOffline, OfflineItem, pendingOps, removeOffline } from "../lib/offline";
import { Empty, fmtDateTime, PageHeader, Spinner } from "../components/ui";

export default function Offline() {
  const { user } = useAuth(); const [items, setItems] = useState<OfflineItem[] | null>(null); const [pending, setPending] = useState(0); const [msg, setMsg] = useState("");
  const load = async () => { setItems(await listOffline(user!.id)); setPending((await pendingOps()).length); };
  useEffect(() => { void load(); }, []); // eslint-disable-line
  if (!items) return <Spinner />;
  const topics = items.filter((i) => i.kind === "topic");
  return (
    <div className="space-y-4"><PageHeader title="Offline library" subtitle="Notes saved on this device. Each copy has a licence that ends at your access expiry or after 7 days, whichever is first, and all copies are removed when you sign out." />
      {pending > 0 && <div className="card flex items-center justify-between border-amber-200 bg-amber-50 text-sm"><span>{pending} change(s) waiting to sync.</span><button className="btn-ghost" onClick={async () => { try { const n = await flushQueue(); setMsg(`Synced ${n} change(s).`); } catch { setMsg("Still offline: will retry automatically."); } await load(); }}>Sync now</button></div>}
      {msg && <p role="status" className="text-sm text-teal-700">{msg}</p>}
      {!topics.length ? <Empty>Nothing saved yet. Open a topic and choose “Save for offline”.</Empty> :
        <ul className="space-y-2">{topics.map((t) => <li key={t.key} className="card flex flex-wrap items-center justify-between gap-2 !p-3"><div><Link className="font-medium text-teal-700 hover:underline" to={`/topics/${t.slug}`}>{t.title}</Link><p className="text-xs text-slate-500">Saved {fmtDateTime(new Date(t.savedAt).toISOString())} · licence until {fmtDateTime(new Date(t.licenceUntil).toISOString())}</p></div><button className="btn-ghost !min-h-[36px] !py-1" onClick={async () => { await removeOffline(user!.id, "topic", t.slug); await removeOffline(user!.id, "pdf", t.slug); await load(); }}>Remove</button></li>)}</ul>}
      <p className="text-xs text-slate-500">Offline licensing is enforced in the app on this device. It limits casual sharing but cannot stop a determined device owner.</p>
    </div>
  );
}
