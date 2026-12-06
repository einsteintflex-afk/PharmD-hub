import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { downloadFile, get } from "../lib/api";
import { Badge, Empty, ErrorBox, fmtDate, PageHeader, Spinner, useQuery } from "../components/ui";

export default function Guidelines() {
  const [sp] = useSearchParams();
  const [q, setQ] = useState(sp.get("q") ?? ""); const [org, setOrg] = useState(""); const [cat, setCat] = useState(""); const [err, setErr] = useState("");
  const facets = useQuery(() => get<any>("/api/guidelines/facets"), []);
  const { data, error, loading, reload } = useQuery(() => get<any[]>(`/api/guidelines?${new URLSearchParams({ ...(q ? { q } : {}), ...(org ? { organisation: org } : {}), ...(cat ? { category: cat } : {}) })}`), [q, org, cat]);
  return (
    <div><PageHeader title="Guideline library" subtitle="Links to the official publishers. Documents are hosted here only where the licence allows." />
      <div className="mb-4 grid gap-2 sm:grid-cols-3">
        <input className="input" aria-label="Search guidelines" placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input" aria-label="Organisation" value={org} onChange={(e) => setOrg(e.target.value)}><option value="">All organisations</option>{facets.data?.organisations.map((o: string) => <option key={o}>{o}</option>)}</select>
        <select className="input" aria-label="Category" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All categories</option>{facets.data?.categories.map((o: string) => <option key={o}>{o}</option>)}</select>
      </div>
      {err && <p role="alert" className="mb-2 text-sm text-red-700">{err}</p>}
      {loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : !data!.length ? <Empty>No guidelines match.</Empty> :
        <ul className="space-y-3">{data!.map((g) => (
          <li key={g.id} className="card"><div className="flex flex-wrap items-start justify-between gap-2"><h2 className="!text-base">{g.title}</h2><div className="flex gap-1"><Badge tone="navy">{g.organisation}</Badge><Badge>{g.category}</Badge></div></div>
            {g.summary && <p className="mt-1 text-sm text-slate-600">{g.summary}</p>}
            <p className="mt-1 text-xs text-slate-500">{[g.version_info, g.published_on && fmtDate(g.published_on)].filter(Boolean).join(" · ")}</p>
            {g.licence_note && <p className="mt-1 text-xs italic text-slate-500">{g.licence_note}</p>}
            <div className="mt-2 flex flex-wrap gap-2"><a className="btn-ghost !min-h-[36px] !py-1" href={g.source_url} target="_blank" rel="noopener noreferrer">Open official source ↗</a>{g.file_id && <button className="btn-ghost !min-h-[36px] !py-1" onClick={() => downloadFile(`/api/files/${g.file_id}`, `${g.title}.pdf`).catch((e) => setErr(e.message))}>Download PDF</button>}</div></li>))}</ul>}
    </div>
  );
}
