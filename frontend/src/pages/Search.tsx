import { Link, useSearchParams } from "react-router-dom";
import { get } from "../lib/api";
import { Badge, Empty, ErrorBox, PageHeader, Spinner, useQuery } from "../components/ui";

export default function Search() {
  const [sp, setSp] = useSearchParams(); const q = sp.get("q") ?? ""; const type = sp.get("type") ?? "";
  const { data, error, loading, reload } = useQuery(() => q.trim().length < 2 ? Promise.resolve(null) : get<any>(`/api/search?q=${encodeURIComponent(q)}${type ? `&types=${type}` : ""}`), [q, type]);
  return (
    <div><PageHeader title="Search" subtitle={q ? `Results for “${q}”` : "Search topics, drugs, interactions, guidelines, questions, PDFs and news."} />
      <select className="input mb-4 max-w-xs" aria-label="Filter by type" value={type} onChange={(e) => setSp({ q, ...(e.target.value ? { type: e.target.value } : {}) })}><option value="">All types</option>{["topic", "drug", "interaction", "guideline", "question", "pdf", "news"].map((t) => <option key={t}>{t}</option>)}</select>
      {q.trim().length < 2 ? <Empty>Type at least 2 characters in the search box.</Empty> : loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : !data?.results.length ? <Empty>No results.</Empty> :
        <>{data.premium_hidden && <p className="mb-3 rounded-lg bg-amber-50 p-2 text-sm text-amber-900">Drugs, interactions, questions and PDFs are hidden because your access is not active. <Link className="underline" to="/subscription">Subscribe</Link></p>}
          <ul className="space-y-2">{data.results.map((r: any, i: number) => <li key={i} className="card !p-3"><div className="flex items-center justify-between gap-2">{r.external || r.url.startsWith("/api/") ? <a className="font-medium text-teal-700 hover:underline" href={r.url} target="_blank" rel="noopener noreferrer">{r.title}</a> : <Link className="font-medium text-teal-700 hover:underline" to={r.url}>{r.title}</Link>}<span className="flex gap-1"><Badge tone="navy">{r.type}</Badge>{r.locked && <Badge tone="amber">🔒 Premium</Badge>}</span></div><p className="text-xs text-slate-500">{r.subtitle}</p></li>)}</ul></>}
    </div>
  );
}
