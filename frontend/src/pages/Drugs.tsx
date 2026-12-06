import { useState } from "react";
import { Link, Route, Routes, useParams } from "react-router-dom";
import { get } from "../lib/api";
import { Badge, Empty, ErrorBox, PageHeader, Spinner, useQuery } from "../components/ui";

const LABELS: [string, string][] = [["mechanism", "Mechanism of action"], ["indications", "Indications"], ["dosage", "Dosage"], ["administration", "Administration"], ["contraindications", "Contraindications"], ["precautions", "Precautions"], ["adverse_effects", "Adverse effects"], ["pregnancy", "Pregnancy"], ["breastfeeding", "Breastfeeding"], ["renal_impairment", "Renal impairment"], ["hepatic_impairment", "Hepatic impairment"], ["monitoring", "Monitoring"], ["counselling", "Counselling"]];

function List() {
  const [q, setQ] = useState("");
  const { data, error, loading, reload } = useQuery(() => get<any[]>(`/api/drugs?limit=200${q.length >= 2 ? `&q=${encodeURIComponent(q)}` : ""}`), [q.length >= 2 ? q : ""]);
  return (
    <div><PageHeader title="Drug library" subtitle="Curated monographs. Fields without verified data are shown as not available rather than guessed." />
      <input className="input mb-4" aria-label="Search drugs" placeholder="Search generic, brand or class…" value={q} onChange={(e) => setQ(e.target.value)} />
      {loading ? <Spinner /> : error ? <ErrorBox error={error} onRetry={reload} /> : !data!.length ? <Empty>No drugs found.</Empty> :
        <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{data!.map((d) => <li key={d.slug}><Link to={`/drugs/${d.slug}`} className="card block !p-3 hover:border-teal-300"><div className="font-semibold">{d.generic_name}</div><div className="text-xs text-slate-500">{d.therapeutic_class}</div>{d.brand_names?.length > 0 && <div className="mt-1 text-xs">{d.brand_names.join(", ")}</div>}</Link></li>)}</ul>}</div>
  );
}

function Detail() {
  const { slug } = useParams();
  const { data: d, error, loading, reload } = useQuery(() => get<any>(`/api/drugs/${slug}`), [slug]);
  if (loading) return <Spinner />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const m = d.monograph ?? {};
  return (
    <article className="space-y-3"><Link className="text-sm text-teal-700 hover:underline" to="/drugs">← Drug library</Link>
      <div><h1>{d.generic_name}</h1><div className="mt-1 flex flex-wrap gap-2"><Badge tone="navy">{d.therapeutic_class}</Badge>{d.brand_names?.map((b: string) => <Badge key={b}>{b}</Badge>)}</div></div>
      {LABELS.map(([k, l]) => <section key={k} className="card"><h2 className="mb-1 !text-base">{l}</h2>{m[k] ? (Array.isArray(m[k]) ? <ul className="list-disc pl-5 text-sm">{m[k].map((x: string, i: number) => <li key={i}>{x}</li>)}</ul> : <p className="whitespace-pre-line text-sm">{String(m[k])}</p>) : <p className="text-sm italic text-slate-400">Not available in the curated record.</p>}</section>)}
      <section className="card"><h2 className="mb-1 !text-base">Curated interactions</h2>{d.interactions.length ? <ul className="text-sm">{d.interactions.map((i: any, n: number) => <li key={n} className="flex justify-between border-b border-slate-100 py-1"><span>{i.with}</span><Badge tone={i.severity === "minor" ? "slate" : i.severity === "moderate" ? "amber" : "red"}>{i.severity}</Badge></li>)}</ul> : <p className="text-sm italic text-slate-400">None recorded. This does not mean none exist.</p>}<Link className="btn-ghost mt-2" to={`/interactions?drug=${d.slug}`}>Open in interaction checker</Link></section>
      {m.references?.length > 0 && <section className="card"><h2 className="mb-1 !text-base">References</h2><ol className="list-decimal pl-5 text-xs">{m.references.map((r: string, i: number) => <li key={i}>{r}</li>)}</ol></section>}
      <p className="text-xs text-slate-500">Educational reference only. Confirm against current product labelling and national guidelines.</p></article>
  );
}
export default function Drugs() { return <Routes><Route index element={<List />} /><Route path=":slug" element={<Detail />} /></Routes>; }
