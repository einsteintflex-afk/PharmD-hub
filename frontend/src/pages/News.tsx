import { useState } from "react";
import { get } from "../lib/api";
import { Badge, Empty, ErrorBox, fmtDate, PageHeader, Spinner, useQuery } from "../components/ui";

export default function News() {
  const [q, setQ] = useState(""); const [cat, setCat] = useState("");
  const { data, error, loading, reload } = useQuery(() => get<any[]>(`/api/news?${new URLSearchParams({ ...(q ? { q } : {}), ...(cat ? { category: cat } : {}) })}`), [q, cat]);
  return (
    <div><PageHeader title="Pharmacy & health news" subtitle="Headlines from public RSS/Atom feeds, linked to the original publisher. Nothing here is written by this platform." />
      <div className="mb-4 grid gap-2 sm:grid-cols-2"><input className="input" aria-label="Search news" placeholder="Search headlines…" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input" aria-label="Category" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All categories</option>{["regulatory", "public-health", "pharmacy-practice", "research", "general"].map((c) => <option key={c}>{c}</option>)}</select></div>
      {loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : !data!.length ? <Empty>No news items yet. Items appear after an administrator fetches the configured feeds. Nothing is shown unless it came from a real feed.</Empty> :
        <ul className="space-y-3">{data!.map((n) => <li key={n.id} className="card"><a className="font-semibold text-teal-700 hover:underline" href={n.url} target="_blank" rel="noopener noreferrer">{n.title} ↗</a><p className="mt-1 text-xs text-slate-500">{n.source_name} · {fmtDate(n.published_at)} <Badge>{n.category}</Badge></p>{n.summary && <p className="mt-1 text-sm text-slate-600">{n.summary}</p>}</li>)}</ul>}
    </div>
  );
}
