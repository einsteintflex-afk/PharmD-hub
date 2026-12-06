import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { get } from "../lib/api";
import { Badge, Empty, ErrorBox, PageHeader, Spinner, useQuery } from "../components/ui";

export default function RotationDetail() {
  const { slug } = useParams();
  const [q, setQ] = useState(""); const [spec, setSpec] = useState("");
  const { data, error, loading, reload } = useQuery(() => get<any>(`/api/rotations/${slug}?${new URLSearchParams({ ...(q ? { q } : {}), ...(spec ? { specialty: spec } : {}) })}`), [slug, q, spec]);
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const groups: Record<string, any[]> = {};
  (data?.topics ?? []).forEach((t: any) => (groups[t.specialty] ??= []).push(t));
  return (
    <div>
      <PageHeader title={data?.name ?? "Rotation"} subtitle={data?.description} actions={<Link className="btn-ghost" to="/rotations">All rotations</Link>} />
      <div className="mb-4 grid gap-2 sm:grid-cols-2">
        <input className="input" aria-label="Filter topics" placeholder="Filter topics…" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input" aria-label="Specialty" value={spec} onChange={(e) => setSpec(e.target.value)}><option value="">All specialties</option>{data?.specialties.map((s: string) => <option key={s}>{s}</option>)}</select>
      </div>
      {loading && !data ? <Spinner /> : Object.keys(groups).length === 0 ? <Empty>No topics match your filter.</Empty> :
        Object.entries(groups).map(([g, ts]) => (
          <section key={g} className="mb-5"><h2 className="mb-2">{g}</h2>
            <ul className="grid gap-2 sm:grid-cols-2">{ts.map((t) => (
              <li key={t.id}><Link to={`/topics/${t.slug}`} className="card flex items-center justify-between !p-3 hover:border-teal-300">
                <span className="text-sm font-medium">{t.title}</span>
                <span className="flex shrink-0 gap-1">{t.completed && <Badge tone="green">Done</Badge>}{t.content_level === "complete" ? <Badge tone="teal">Complete</Badge> : t.content_level === "partial" ? <Badge tone="amber">Partial</Badge> : <Badge>In preparation</Badge>}</span></Link></li>))}</ul></section>))}
    </div>
  );
}
