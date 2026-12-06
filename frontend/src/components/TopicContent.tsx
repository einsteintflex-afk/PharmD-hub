import { ReactNode, useState } from "react";

export const SECTION_LABELS: Record<string, string> = {
  definition: "Definition", classification: "Classification", epidemiology: "Epidemiology", aetiology: "Aetiology", risk_factors: "Risk factors",
  pathophysiology: "Pathophysiology", clinical_presentation: "Clinical presentation", diagnosis: "Diagnosis", differential_diagnosis: "Differential diagnosis",
  investigations: "Investigations", lab_interpretation: "Interpretation of laboratory results", treatment_objectives: "Treatment objectives",
  non_pharmacological: "Non-pharmacological management", pharmacological: "Pharmacological management", mechanisms: "Drug mechanisms of action",
  dosages: "Dosages and administration", dose_adjustments: "Dose adjustments", contraindications: "Contraindications", adverse_reactions: "Adverse drug reactions",
  interactions: "Drug interactions", monitoring: "Monitoring", special_populations: "Special populations", pharmaceutical_care: "Pharmaceutical care",
  counselling: "Patient counselling", clinical_cases: "Clinical cases (fictional)", clinical_pearls: "Clinical pearls", examination_questions: "Examination questions", references: "References",
};

export type Algo = { title: string; nodes: { text: string; type?: string }[] };

/** Accessible SVG flowchart for treatment algorithms (decision nodes in amber). */
export function Algorithm({ algo }: { algo: Algo }) {
  const W = 560, BH = 44, GAP = 26, pad = 12;
  const H = pad * 2 + algo.nodes.length * BH + (algo.nodes.length - 1) * GAP;
  const wrap = (t: string) => { const words = t.split(" "); const lines: string[] = []; let cur = ""; for (const w of words) { if ((cur + " " + w).trim().length > 68) { lines.push(cur); cur = w; } else cur = (cur + " " + w).trim(); } if (cur) lines.push(cur); return lines.slice(0, 2); };
  return (
    <figure className="my-3 overflow-x-auto rounded-xl border border-slate-200 bg-white p-3">
      <figcaption className="mb-2 text-sm font-semibold text-navy-800">{algo.title}</figcaption>
      <svg role="img" aria-label={`Algorithm: ${algo.title}`} viewBox={`0 0 ${W} ${H}`} className="mx-auto h-auto w-full min-w-[420px] max-w-[640px]">
        <defs><marker id="arr" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#0B2447" /></marker></defs>
        {algo.nodes.map((n, i) => {
          const y = pad + i * (BH + GAP); const d = n.type === "decision"; const lines = wrap(n.text);
          return (
            <g key={i}>
              <rect x={30} y={y} width={W - 60} height={BH} rx={d ? 22 : 8} fill={d ? "#FFF4D6" : "#E8F8F9"} stroke={d ? "#C98A00" : "#0E9AA7"} strokeWidth={1.5} />
              {lines.map((l, j) => <text key={j} x={W / 2} y={y + (lines.length === 1 ? BH / 2 + 4 : 18 + j * 14)} textAnchor="middle" fontSize="12" fill="#0B2447">{l}</text>)}
              {i < algo.nodes.length - 1 && <line x1={W / 2} y1={y + BH} x2={W / 2} y2={y + BH + GAP - 2} stroke="#0B2447" strokeWidth={1.5} markerEnd="url(#arr)" />}
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

function Table({ t }: { t: { headers: string[]; rows: string[][] } }) {
  return (
    <div className="table-wrap my-3"><table className="tbl"><thead><tr>{t.headers.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
      <tbody>{t.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></div>
  );
}

// Plain-text rendering only: no dangerouslySetInnerHTML anywhere, so stored content cannot execute script.
function Value({ v }: { v: any }): ReactNode {
  if (v == null) return null;
  if (typeof v === "string") return <p className="whitespace-pre-line leading-relaxed">{v}</p>;
  if (Array.isArray(v)) return <ul className="list-disc space-y-1 pl-5">{v.map((x, i) => <li key={i}>{typeof x === "string" ? x : <Value v={x} />}</li>)}</ul>;
  return (
    <div className="space-y-2">
      {v.title && <h3>{v.title}</h3>}
      {v.text && <p className="whitespace-pre-line leading-relaxed">{v.text}</p>}
      {v.bullets && <ul className="list-disc space-y-1 pl-5">{v.bullets.map((b: string, i: number) => <li key={i}>{b}</li>)}</ul>}
      {v.table && <Table t={v.table} />}
      {v.algorithm && <Algorithm algo={v.algorithm} />}
    </div>
  );
}

function Questions({ qs }: { qs: any[] }) {
  const [show, setShow] = useState<Record<number, boolean>>({});
  return (
    <ol className="space-y-4">
      {qs.map((q, i) => (
        <li key={i} className="rounded-xl bg-slate-50 p-3">
          <p className="font-medium">{typeof q === "string" ? q : q.q}</p>
          {q.options && <ul className="mt-1 space-y-0.5">{q.options.map((o: string, j: number) => <li key={j}><b>{String.fromCharCode(65 + j)}.</b> {o}</li>)}</ul>}
          {q.answer && <><button className="btn-ghost mt-2 !min-h-[36px] !py-1" aria-expanded={!!show[i]} onClick={() => setShow({ ...show, [i]: !show[i] })}>{show[i] ? "Hide answer" : "Show answer"}</button>
            {show[i] && <p className="mt-2 rounded-lg bg-teal-50 p-2 text-sm"><b>Answer {q.answer}.</b> {q.explanation}</p>}</>}
        </li>
      ))}
    </ol>
  );
}

export default function TopicContent({ content, order, onRead }: { content: Record<string, any>; order: string[]; onRead?: (k: string) => void }) {
  const keys = order.filter((k) => content[k]);
  const [open, setOpen] = useState<Record<string, boolean>>({ [keys[0]]: true });
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2 text-sm">
        <button className="btn-ghost !min-h-[36px] !py-1" onClick={() => setOpen(Object.fromEntries(keys.map((k) => [k, true])))}>Expand all</button>
        <button className="btn-ghost !min-h-[36px] !py-1" onClick={() => setOpen({})}>Collapse all</button>
      </div>
      {keys.map((k, n) => (
        <section key={k} id={`sec-${k}`} className="card !p-0 overflow-hidden">
          <h2 className="!text-base">
            <button className="flex w-full items-center justify-between px-4 py-3 text-left" aria-expanded={!!open[k]} onClick={() => { setOpen({ ...open, [k]: !open[k] }); if (!open[k]) onRead?.(k); }}>
              <span><span className="mr-2 text-teal-600">{n + 1}.</span>{SECTION_LABELS[k] ?? k}</span><span aria-hidden>{open[k] ? "−" : "+"}</span>
            </button>
          </h2>
          {open[k] && (
            <div className="border-t border-slate-100 px-4 py-3 text-sm text-slate-700">
              {k === "examination_questions" ? <Questions qs={content[k]} /> :
                k === "clinical_cases" ? <div className="space-y-3">{content[k].map((c: any, i: number) => <div key={i} className="rounded-xl bg-navy-50 p-3"><b>{c.title}</b><p className="mt-1">{c.text}</p></div>)}</div> :
                k === "clinical_pearls" ? <ul className="space-y-2">{content[k].map((p: string, i: number) => <li key={i} className="rounded-lg border border-amber-200 bg-amber-50 p-2">★ {p}</li>)}</ul> :
                k === "references" ? <ol className="list-decimal space-y-1 pl-5 text-xs">{content[k].map((r: string, i: number) => <li key={i}>{r}</li>)}</ol> :
                <Value v={content[k]} />}
            </div>
          )}
        </section>
      ))}
      {(content.algorithms ?? []).map((a: Algo, i: number) => <Algorithm key={i} algo={a} />)}
    </div>
  );
}
