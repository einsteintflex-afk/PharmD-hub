import { FormEvent, useState } from "react";
import { ApiError, get, post } from "../lib/api";
import { calculators, CalcError, CalcOut } from "../lib/calculators";
import { Field, PageHeader, Spinner, ErrorBox, useQuery } from "../components/ui";

type F = { k: string; label: string; type?: "number" | "select" | "text" | "date"; opts?: string[]; optional?: boolean; step?: string; hint?: string };
const SEX: F = { k: "sex", label: "Sex", type: "select", opts: ["male", "female"] };
const W: F = { k: "weight_kg", label: "Weight (kg)" }; const H: F = { k: "height_cm", label: "Height (cm)" };
const CALCS: { id: string; name: string; group: string; fields: F[]; defaults?: Record<string, any>; example: string }[] = [
  { id: "cockcroft-gault", name: "Creatinine clearance (Cockcroft-Gault)", group: "Renal", fields: [{ k: "age", label: "Age (years)" }, SEX, W, { k: "scr", label: "Serum creatinine" }, { k: "scr_unit", label: "Unit", type: "select", opts: ["umol/L", "mg/dL"] }, { ...H, optional: true, hint: "Optional: adds IBW and adjusted-weight CrCl" }], defaults: { scr_unit: "umol/L", sex: "male" }, example: "65 y male, 70 kg, SCr 120 µmol/L" },
  { id: "egfr", name: "eGFR (CKD-EPI 2021)", group: "Renal", fields: [{ k: "age", label: "Age (years)" }, SEX, { k: "scr", label: "Serum creatinine" }, { k: "scr_unit", label: "Unit", type: "select", opts: ["umol/L", "mg/dL"] }], defaults: { scr_unit: "umol/L", sex: "female" }, example: "50 y female, SCr 1.0 mg/dL" },
  { id: "bmi", name: "Body mass index", group: "Body size", fields: [W, H], example: "80 kg, 175 cm" },
  { id: "ibw", name: "Ideal body weight (Devine)", group: "Body size", fields: [SEX, H], defaults: { sex: "male" }, example: "male, 175 cm" },
  { id: "bsa", name: "Body surface area (Mosteller)", group: "Body size", fields: [W, H], example: "70 kg, 175 cm" },
  { id: "corrected-calcium", name: "Corrected calcium", group: "Laboratory", fields: [{ k: "calcium", label: "Total calcium", step: "0.01" }, { k: "albumin", label: "Albumin (g/L)" }, { k: "unit", label: "Calcium unit", type: "select", opts: ["mmol/L", "mg/dL"] }], defaults: { unit: "mmol/L" }, example: "Ca 2.0 mmol/L, albumin 25 g/L" },
  { id: "anion-gap", name: "Anion gap", group: "Laboratory", fields: [{ k: "na", label: "Sodium (mmol/L)" }, { k: "cl", label: "Chloride (mmol/L)" }, { k: "hco3", label: "Bicarbonate (mmol/L)" }], example: "Na 140, Cl 100, HCO₃ 24" },
  { id: "iv-rate", name: "IV infusion rate", group: "Infusion", fields: [{ k: "volume_ml", label: "Volume (mL)" }, { k: "hours", label: "Duration (hours)", step: "0.01" }], example: "1000 mL over 8 h" },
  { id: "iv-dose-rate", name: "Infusion pump rate from dose", group: "Infusion", fields: [{ k: "dose", label: "Dose" }, { k: "dose_unit", label: "Dose unit", type: "select", opts: ["mg/h", "mcg/min", "mcg/kg/min", "mg/kg/h"] }, { ...W, optional: true, hint: "Needed for per-kg doses" }, { k: "conc_mg_per_ml", label: "Concentration (mg/mL)", step: "0.0001" }], defaults: { dose_unit: "mcg/kg/min" }, example: "5 mcg/kg/min, 70 kg, 1.6 mg/mL" },
  { id: "drops-per-minute", name: "Drops per minute", group: "Infusion", fields: [{ k: "volume_ml", label: "Volume (mL)" }, { k: "hours", label: "Duration (hours)", step: "0.01" }, { k: "drop_factor", label: "Drop factor (drops/mL)", type: "select", opts: ["10", "15", "20", "60"] }], defaults: { drop_factor: "20" }, example: "500 mL over 4 h, 20 drops/mL" },
  { id: "paediatric-dose", name: "Paediatric weight-based dose", group: "Dosing", fields: [W, { k: "mg_per_kg", label: "Dose (mg/kg)", step: "0.01" }, { k: "per", label: "Dose is per", type: "select", opts: ["dose", "day"] }, { k: "doses_per_day", label: "Doses per day" }, { k: "max_single_mg", label: "Max single dose (mg)", optional: true }, { k: "max_daily_mg", label: "Max daily dose (mg)", optional: true }, { k: "conc_mg_per_ml", label: "Liquid strength (mg/mL)", optional: true, step: "0.01" }], defaults: { per: "dose", doses_per_day: "4" }, example: "12 kg, 15 mg/kg per dose, 4 doses/day" },
  { id: "unit-conversion", name: "Unit conversion", group: "Dosing", fields: [{ k: "value", label: "Value", step: "any" }, { k: "from_unit", label: "From", type: "text" }, { k: "to_unit", label: "To", type: "text" }, { k: "molar_mass", label: "Molar mass (g/mol)", optional: true, hint: "Only for mg ↔ mmol" }], defaults: { from_unit: "mg", to_unit: "mcg" }, example: "5 mg → mcg. Also kg/g/mg/mcg/ng, L/dL/mL, lb↔kg, °C↔F (C, F), glucose, creatinine" },
  { id: "dilution", name: "Dilution (C₁V₁ = C₂V₂)", group: "Pharmaceutics", fields: [{ k: "c1", label: "C₁ (stock conc.)", optional: true, step: "any" }, { k: "v1", label: "V₁ (stock vol.)", optional: true, step: "any" }, { k: "c2", label: "C₂ (final conc.)", optional: true, step: "any" }, { k: "v2", label: "V₂ (final vol.)", optional: true, step: "any" }], example: "Leave exactly one blank: C₁ 10, C₂ 2, V₂ 100 → V₁" },
  { id: "percentage-strength", name: "Percentage strength", group: "Pharmaceutics", fields: [{ k: "kind", label: "Type", type: "select", opts: ["w/v", "w/w", "v/v"] }, { k: "percent", label: "Percent", optional: true, step: "any" }, { k: "amount", label: "Amount of solute", optional: true, step: "any" }, { k: "total", label: "Total (mL or g)", step: "any" }], defaults: { kind: "w/v" }, example: "0.9 % w/v in 500 mL (leave amount blank)" },
  { id: "alligation", name: "Alligation alternate", group: "Pharmaceutics", fields: [{ k: "high", label: "Higher strength", step: "any" }, { k: "low", label: "Lower strength", step: "any" }, { k: "target", label: "Desired strength", step: "any" }], example: "20 % and 5 % to make 10 %" },
  { id: "maintenance-fluids", name: "Maintenance fluids (Holliday-Segar)", group: "Fluids", fields: [W], example: "25 kg child" },
  { id: "parkland", name: "Burns fluid (Parkland)", group: "Fluids", fields: [W, { k: "tbsa_percent", label: "TBSA burned (%)" }], example: "70 kg, 20 % TBSA" },
  { id: "edd", name: "Estimated delivery date (Naegele)", group: "Obstetrics", fields: [{ k: "lmp_iso", label: "First day of last menstrual period", type: "date" }], example: "LMP 2026-01-10" },
];
const NUMERIC_TEXT = new Set(["from_unit", "to_unit", "kind", "per", "dose_unit", "unit", "scr_unit", "sex", "lmp_iso"]);

function Calc({ c }: { c: typeof CALCS[number] }) {
  const [v, setV] = useState<Record<string, string>>(c.defaults ? Object.fromEntries(Object.entries(c.defaults).map(([k, x]) => [k, String(x)])) : {});
  const [out, setOut] = useState<CalcOut | null>(null); const [err, setErr] = useState("");
  const run = (e: FormEvent) => {
    e.preventDefault(); setErr(""); setOut(null);
    const input: Record<string, any> = {};
    for (const f of c.fields) { const raw = v[f.k]; if (raw === undefined || raw === "") continue; input[f.k] = NUMERIC_TEXT.has(f.k) || f.type === "select" && isNaN(Number(raw)) ? raw : Number(raw); }
    try { setOut(calculators[c.id](input)); } catch (x) { setErr(x instanceof CalcError ? x.message : "Check the inputs"); }
  };
  return (
    <form onSubmit={run} className="space-y-3" aria-label={c.name}>
      <p className="text-xs text-slate-500">Example: {c.example}</p>
      <div className="grid gap-3 sm:grid-cols-2">{c.fields.map((f) => (
        <Field key={f.k} label={f.label + (f.optional ? " (optional)" : "")} hint={f.hint}>
          {f.type === "select" ? <select className="input" value={v[f.k] ?? ""} onChange={(e) => setV({ ...v, [f.k]: e.target.value })}>{f.opts!.map((o) => <option key={o}>{o}</option>)}</select>
            : <input className="input" inputMode={f.type === "text" || f.type === "date" ? undefined : "decimal"} type={f.type === "date" ? "date" : f.type === "text" ? "text" : "number"} step={f.step ?? "any"} value={v[f.k] ?? ""} onChange={(e) => setV({ ...v, [f.k]: e.target.value })} />}
        </Field>))}</div>
      <button className="btn-teal">Calculate</button>
      {err && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-red-700">{err}</p>}
      {out && (
        <div role="status" data-testid="calc-result" className="space-y-2 rounded-xl border border-teal-200 bg-teal-50 p-3">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">{Object.entries(out.result).map(([k, x]) => <div key={k} className="contents"><dt className="text-slate-600">{k.replace(/_/g, " ")}</dt><dd className="font-semibold text-navy-800">{x === null ? "—" : String(x)}</dd></div>)}</dl>
          <p className="text-xs text-slate-500">Unit: {out.unit}</p>
          <p className="text-sm">{out.interpretation}</p>
          <p className="text-xs"><b>Formula:</b> {out.formula}</p>
          {out.warnings.map((w, i) => <p key={i} className="rounded-lg bg-amber-50 p-2 text-xs text-amber-900">⚠ {w}</p>)}
        </div>)}
    </form>
  );
}

function RenalLookup() {
  const [slug, setSlug] = useState(""); const [crcl, setCrcl] = useState(""); const [res, setRes] = useState<any>(null); const [err, setErr] = useState("");
  const drugs = useQuery(() => get<any[]>("/api/drugs?limit=200"), []);
  const go = async (e: FormEvent) => { e.preventDefault(); setErr(""); setRes(null); try { setRes(await post("/api/calculators/renal-dose/lookup", { drug_slug: slug, crcl: Number(crcl) })); } catch (x) { setErr((x as Error).message); } };
  return (
    <form onSubmit={go} className="space-y-3"><p className="text-xs text-slate-500">Looks up the renal dose band stored in the drug library. Drugs without curated bands report “no data” rather than a guess.</p>
      <div className="grid gap-3 sm:grid-cols-2"><Field label="Drug"><select className="input" value={slug} onChange={(e) => setSlug(e.target.value)} required><option value="">Select…</option>{drugs.data?.map((d) => <option key={d.slug} value={d.slug}>{d.generic_name}</option>)}</select></Field>
        <Field label="CrCl (mL/min)"><input className="input" type="number" step="any" value={crcl} onChange={(e) => setCrcl(e.target.value)} required /></Field></div>
      <button className="btn-teal">Look up</button>{err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      {res && <pre className="overflow-x-auto rounded-xl bg-teal-50 p-3 text-xs">{JSON.stringify(res, null, 2)}</pre>}</form>
  );
}

export default function Calculators() {
  const gate = useQuery(async () => { try { return await get("/api/calculators"); } catch (e) { if (e instanceof ApiError && e.status === 0) return []; throw e; } }, []);
  const [sel, setSel] = useState("cockcroft-gault");
  if (gate.loading) return <Spinner />;
  if (gate.error) return <ErrorBox error={gate.error} onRetry={gate.reload} />;
  const groups = [...new Set(CALCS.map((c) => c.group))]; const cur = CALCS.find((c) => c.id === sel);
  return (
    <div>
      <PageHeader title="Clinical calculators" subtitle="Every result shows its formula, units and warnings. Check against local protocols and clinical judgement." />
      <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
        <nav aria-label="Calculators" className="card !p-2 lg:max-h-[75vh] lg:overflow-y-auto">
          {groups.map((g) => <div key={g}><div className="px-2 pt-2 text-xs font-semibold uppercase text-slate-400">{g}</div>
            {CALCS.filter((c) => c.group === g).map((c) => <button key={c.id} onClick={() => setSel(c.id)} aria-current={sel === c.id} className={`block w-full rounded-lg px-2 py-2 text-left text-sm ${sel === c.id ? "bg-navy-800 text-white" : "hover:bg-slate-100"}`}>{c.name}</button>)}</div>)}
          <div className="px-2 pt-2 text-xs font-semibold uppercase text-slate-400">Drug library</div>
          <button onClick={() => setSel("renal")} aria-current={sel === "renal"} className={`block w-full rounded-lg px-2 py-2 text-left text-sm ${sel === "renal" ? "bg-navy-800 text-white" : "hover:bg-slate-100"}`}>Renal dose lookup</button>
        </nav>
        <section className="card"><h2 className="mb-3">{sel === "renal" ? "Renal dose lookup" : cur?.name}</h2>{sel === "renal" ? <RenalLookup /> : <Calc key={sel} c={cur!} />}</section>
      </div>
    </div>
  );
}
