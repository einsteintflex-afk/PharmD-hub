import { FormEvent, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { get, post } from "../lib/api";
import { Badge, Empty, ErrorBox, PageHeader, Spinner, useQuery } from "../components/ui";

const TONE: Record<string, "red" | "amber" | "slate" | "navy"> = { contraindicated: "red", major: "red", moderate: "amber", minor: "slate" };

export default function Interactions() {
  const [sp] = useSearchParams();
  const [chosen, setChosen] = useState<{ slug: string; name: string }[]>([]); const [q, setQ] = useState("");
  const [res, setRes] = useState<any>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const all = useQuery(() => get<any[]>("/api/drugs?limit=200"), []);
  useEffect(() => { const p = sp.get("drug"); if (p && all.data) { const d = all.data.find((x) => x.slug === p); if (d) setChosen((c) => c.some((x) => x.slug === p) ? c : [...c, { slug: d.slug, name: d.generic_name }]); } }, [sp, all.data]);
  if (all.loading) return <Spinner />;
  if (all.error) return <ErrorBox error={all.error} onRetry={all.reload} />;
  const matches = q.length >= 2 ? all.data!.filter((d) => (d.generic_name + " " + (d.brand_names ?? []).join(" ")).toLowerCase().includes(q.toLowerCase()) && !chosen.some((c) => c.slug === d.slug)).slice(0, 8) : [];
  const run = async (e?: FormEvent) => { e?.preventDefault(); setErr(""); setBusy(true); try { setRes(await post("/api/interactions/check", { drugs: chosen.map((c) => c.slug) })); } catch (x) { setErr((x as Error).message); } setBusy(false); };
  return (
    <div className="space-y-4">
      <PageHeader title="Drug interaction checker" subtitle="Curated records only. Absence of a record never means absence of an interaction." />
      <div className="card space-y-3">
        <label className="label" htmlFor="drugq">Add drugs (generic or brand name)</label>
        <input id="drugq" className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type at least 2 letters…" autoComplete="off" />
        {matches.length > 0 && <ul role="listbox" aria-label="Matching drugs" className="divide-y divide-slate-100 rounded-xl border border-slate-200">{matches.map((d) => <li key={d.slug}><button role="option" aria-selected="false" className="flex min-h-[44px] w-full items-center justify-between px-3 text-left text-sm hover:bg-slate-50" onClick={() => { setChosen([...chosen, { slug: d.slug, name: d.generic_name }]); setQ(""); setRes(null); }}><span>{d.generic_name}</span><span className="text-xs text-slate-500">{d.therapeutic_class}</span></button></li>)}</ul>}
        {q.length >= 2 && !matches.length && <p className="text-sm text-slate-500">No drug in the library matches “{q}”. The library is curated and limited.</p>}
        <div className="flex flex-wrap gap-2" aria-label="Selected drugs">{chosen.map((c) => <span key={c.slug} className="badge bg-navy-50 text-navy-800">{c.name}<button aria-label={`Remove ${c.name}`} className="ml-1" onClick={() => { setChosen(chosen.filter((x) => x.slug !== c.slug)); setRes(null); }}>×</button></span>)}</div>
        <button className="btn-teal" disabled={chosen.length < 2 || busy} onClick={() => run()}>{busy ? "Checking…" : "Check interactions"}</button>
        {chosen.length < 2 && <p className="text-xs text-slate-500">Select at least two drugs.</p>}
        {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      </div>
      {res && (
        <div className="space-y-3" data-testid="interaction-results">
          {res.interactions.length === 0 ? <Empty>No curated interaction record was found for this combination.</Empty> :
            res.interactions.map((h: any, i: number) => (
              <article key={i} className="card"><div className="flex flex-wrap items-center justify-between gap-2"><h2>{h.drug_a} + {h.drug_b}</h2><div className="flex gap-1"><Badge tone={TONE[h.severity] ?? "slate"}>{h.severity}</Badge>{!h.verified && <Badge tone="amber">Pending pharmacist review</Badge>}</div></div>
                <dl className="mt-2 space-y-1 text-sm">{[["Mechanism", h.mechanism], ["Clinical effect", h.consequence], ["Management", h.management], ["Monitoring", h.monitoring]].map(([k, v]) => v && <div key={k}><dt className="inline font-semibold">{k}: </dt><dd className="inline">{v}</dd></div>)}</dl>
                {h.references?.length > 0 && <p className="mt-1 text-xs text-slate-500">Refs: {h.references.join("; ")}</p>}</article>))}
          {res.unknown_drugs.length > 0 && <p className="rounded-lg bg-amber-50 p-2 text-sm text-amber-900">Not in library: {res.unknown_drugs.join(", ")}</p>}
          {res.pairs_without_curated_record.length > 0 && <details className="card text-sm"><summary className="cursor-pointer font-medium">Pairs with no curated record ({res.pairs_without_curated_record.length})</summary><ul className="mt-2 list-disc pl-5">{res.pairs_without_curated_record.map((p: string) => <li key={p}>{p}</li>)}</ul></details>}
          <p className="rounded-xl bg-navy-50 p-3 text-xs text-navy-800" role="note">⚠ {res.disclaimer}</p>
        </div>)}
    </div>
  );
}
