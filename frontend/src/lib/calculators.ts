/** Client-side mirror of backend/app/services/calculators.py so calculators work offline.
 *  Both are verified against shared/calculator_vectors.json. */
export class CalcError extends Error {}
export type CalcOut = { result: Record<string, any>; unit: string; formula: string; interpretation: string; warnings: string[] };
type In = Record<string, any>;

const num = (v: any, name: string, lo: number, hi: number, unit = "") => {
  if (v === null || v === undefined || v === "" || typeof v === "boolean") throw new CalcError(`${name} must be a number`);
  const x = Number(v);
  if (!Number.isFinite(x)) throw new CalcError(`${name} must be a finite number`);
  if (x < lo || x > hi) throw new CalcError(`${name} ${x}${unit} is outside the plausible range (${lo}-${hi}${unit})`);
  return x;
};
const sexOf = (v: any) => { const s = String(v).toLowerCase(); if (s !== "male" && s !== "female") throw new CalcError("sex must be 'male' or 'female'"); return s; };
// Python-compatible rounding (round-half-even is not used in Python for floats the same way; we use the standard decimal-shift rounding)
export const r = (x: number, n = 2) => { const f = 10 ** n; return Math.round((x + Number.EPSILON) * f) / f + 0; };

const scrMgdl = (scr: any, unit: string) => {
  if (unit === "umol/L") return num(scr, "Serum creatinine", 20, 3000, " µmol/L") / 88.4;
  if (unit === "mg/dL") return num(scr, "Serum creatinine", 0.2, 30, " mg/dL");
  throw new CalcError("scr_unit must be 'umol/L' or 'mg/dL'");
};
const ibwOf = (sex: any, h: any) => {
  const s = sexOf(sex); const cm = num(h, "Height", 100, 230, " cm");
  return (s === "male" ? 50 : 45.5) + 2.3 * Math.max(0, cm / 2.54 - 60);
};

export const calculators: Record<string, (i: In) => CalcOut> = {
  "cockcroft-gault": ({ age, sex, weight_kg, scr, scr_unit = "umol/L", height_cm }) => {
    const a = num(age, "Age", 18, 120, " y"); const s = sexOf(sex); const wt = num(weight_kg, "Weight", 20, 350, " kg"); const mg = scrMgdl(scr, scr_unit);
    const f = (w: number) => ((140 - a) * w) / (72 * mg) * (s === "female" ? 0.85 : 1);
    const out: Record<string, any> = { crcl_actual_ml_min: r(f(wt), 1), weight_used_kg: wt };
    const warns = ["Cockcroft-Gault is not validated in age <18, pregnancy, unstable creatinine (AKI), extreme body size or amputees."];
    if (height_cm !== undefined && height_cm !== null && height_cm !== "") {
      const i = ibwOf(s, height_cm); out.ibw_kg = r(i, 1); out.crcl_ibw_ml_min = r(f(Math.min(i, wt)), 1);
      const adj = i + 0.4 * (wt - i); out.adjbw_kg = r(adj, 1); out.crcl_adjbw_ml_min = r(f(adj), 1);
      if (wt > 1.2 * i) warns.push("Actual weight >120% of IBW: use adjusted body weight (shown) for most drugs.");
    }
    const c = out.crcl_actual_ml_min;
    const band = c >= 90 ? "≥90 (normal)" : c >= 60 ? "60-89 (mildly reduced)" : c >= 30 ? "30-59 (moderately reduced)" : c >= 15 ? "15-29 (severely reduced)" : "<15 (kidney failure range)";
    out.band = band;
    return { result: out, unit: "mL/min", formula: "CrCl = (140 − age) × weight(kg) × [0.85 if female] / (72 × SCr mg/dL)  (SCr µmol/L ÷ 88.4 = mg/dL)",
      interpretation: `Estimated creatinine clearance ${c} mL/min — band ${band}. Use the weight convention stated in each drug's labelling.`, warnings: warns };
  },
  egfr: ({ age, sex, scr, scr_unit = "umol/L" }) => {
    const a = num(age, "Age", 18, 120, " y"); const s = sexOf(sex); const mg = scrMgdl(scr, scr_unit);
    const [k, al] = s === "female" ? [0.7, -0.241] : [0.9, -0.302];
    const e = 142 * Math.min(mg / k, 1) ** al * Math.max(mg / k, 1) ** -1.2 * 0.9938 ** a * (s === "female" ? 1.012 : 1);
    const g = e >= 90 ? "G1" : e >= 60 ? "G2" : e >= 45 ? "G3a" : e >= 30 ? "G3b" : e >= 15 ? "G4" : "G5";
    return { result: { egfr_ml_min_1_73m2: r(e, 1), gfr_category: g }, unit: "mL/min/1.73 m²",
      formula: "CKD-EPI 2021 (race-free): 142 × min(SCr/κ,1)^α × max(SCr/κ,1)^−1.200 × 0.9938^age × 1.012 [if female]; κ=0.7 (F)/0.9 (M); α=−0.241 (F)/−0.302 (M); SCr in mg/dL",
      interpretation: `eGFR ${r(e, 1)} mL/min/1.73 m² = KDIGO category ${g}. Staging CKD requires persistence >3 months plus albuminuria assessment.`,
      warnings: ["Indexed to 1.73 m² body surface area; not for drug dosing in extremes of body size (use CrCl or de-indexed eGFR).", "Not valid in AKI, pregnancy, age <18, or conditions altering muscle mass. Equation derived mainly in non-African populations; validation in West Africa is limited."] };
  },
  bmi: ({ weight_kg, height_cm }) => {
    const w = num(weight_kg, "Weight", 2, 350, " kg"); const h = num(height_cm, "Height", 50, 230, " cm"); const b = w / (h / 100) ** 2;
    const cat = b < 18.5 ? "Underweight (<18.5)" : b < 25 ? "Normal (18.5-24.9)" : b < 30 ? "Overweight (25-29.9)" : b < 35 ? "Obesity class I (30-34.9)" : b < 40 ? "Obesity class II (35-39.9)" : "Obesity class III (≥40)";
    return { result: { bmi: r(b, 1), category: cat }, unit: "kg/m²", formula: "BMI = weight(kg) / height(m)²", interpretation: `BMI ${r(b, 1)} kg/m²: ${cat} (WHO adult categories).`,
      warnings: ["Adult categories only; use growth charts for children. BMI does not distinguish fat from muscle; some populations need lower thresholds."] };
  },
  ibw: ({ sex, height_cm, weight_kg }) => {
    const i = ibwOf(sex, height_cm); const res: Record<string, any> = { ibw_kg: r(i, 1) };
    if (weight_kg !== undefined && weight_kg !== null && weight_kg !== "") { const w = num(weight_kg, "Weight", 20, 350, " kg"); res.adjbw_kg = r(i + 0.4 * (w - i), 1); res.percent_of_ibw = r((w / i) * 100, 0); }
    return { result: res, unit: "kg", formula: "Devine: IBW = 50 (M) or 45.5 (F) + 2.3 kg per inch over 60 in; AdjBW = IBW + 0.4 × (actual − IBW)", interpretation: `Ideal body weight ${res.ibw_kg} kg.`, warnings: ["Height <152 cm (60 in) gives the base value only; formula is not valid for children."] };
  },
  "corrected-calcium": ({ calcium, albumin, unit = "mg/dL" }) => {
    let corr: number, lo: number, hi: number, u: string, formula: string;
    if (unit === "mg/dL") { const ca = num(calcium, "Calcium", 4, 20, " mg/dL"); const al = num(albumin, "Albumin", 1, 6, " g/dL"); corr = ca + 0.8 * (4 - al); [lo, hi, u] = [8.5, 10.5, "mg/dL"]; formula = "Corrected Ca (mg/dL) = measured Ca + 0.8 × (4.0 − albumin g/dL)"; }
    else if (unit === "mmol/L") { const ca = num(calcium, "Calcium", 1, 5, " mmol/L"); const al = num(albumin, "Albumin", 10, 60, " g/L"); corr = ca + 0.02 * (40 - al); [lo, hi, u] = [2.12, 2.62, "mmol/L"]; formula = "Corrected Ca (mmol/L) = measured Ca + 0.02 × (40 − albumin g/L)"; }
    else throw new CalcError("unit must be 'mg/dL' or 'mmol/L'");
    const st = corr < lo ? "Low" : corr > hi ? "High" : "Within reference range";
    return { result: { corrected_calcium: r(corr, 2), status: st }, unit: u, formula, interpretation: `Corrected calcium ${r(corr, 2)} ${u} (${st}; typical reference ${lo}-${hi} ${u}, laboratory ranges vary).`,
      warnings: ["Correction is unreliable in critical illness, acidosis and severe hypoalbuminaemia; measure ionised calcium when it matters."] };
  },
  "anion-gap": ({ na, cl, hco3, k, albumin_g_dl }) => {
    const n = num(na, "Sodium", 100, 180, " mmol/L"); const c = num(cl, "Chloride", 60, 140, " mmol/L"); const h = num(hco3, "Bicarbonate", 2, 50, " mmol/L"); const ag = n - (c + h);
    const res: Record<string, any> = { anion_gap: r(ag, 1) };
    if (k !== undefined && k !== null && k !== "") res.anion_gap_with_k = r(ag + num(k, "Potassium", 1.5, 9, " mmol/L"), 1);
    if (albumin_g_dl !== undefined && albumin_g_dl !== null && albumin_g_dl !== "") res.albumin_corrected_ag = r(ag + 2.5 * (4.4 - num(albumin_g_dl, "Albumin", 1, 6, " g/dL")), 1);
    const it = ag > 12 ? "Raised (>12): consider MUDPILES-type causes (e.g. lactate, ketones, uraemia, toxins)." : ag < 4 ? "Low (<4): consider hypoalbuminaemia or lab error." : "Within typical range (≈4-12).";
    return { result: res, unit: "mmol/L", formula: "AG = Na⁺ − (Cl⁻ + HCO₃⁻)  (corrected AG = AG + 2.5 × (4.4 − albumin g/dL))", interpretation: `Anion gap ${r(ag, 1)} mmol/L. ${it}`, warnings: ["Reference ranges depend on the analyser; use your laboratory's range."] };
  },
  "iv-rate": ({ volume_ml, hours, minutes = 0 }) => {
    const v = num(volume_ml, "Volume", 1, 10000, " mL"); const t = num(hours, "Hours", 0, 240) + num(minutes, "Minutes", 0, 59) / 60;
    if (t <= 0) throw new CalcError("Infusion duration must be greater than zero");
    const x = v / t;
    return { result: { rate_ml_per_h: r(x, 1) }, unit: "mL/h", formula: "Rate (mL/h) = volume (mL) ÷ time (h)", interpretation: `Run at ${r(x, 1)} mL/h.`, warnings: ["Check pump limits and drug-specific maximum infusion rates."] };
  },
  "iv-dose-rate": ({ dose, dose_unit, weight_kg, conc_mg_per_ml }) => {
    const d = num(dose, "Dose", 0, 1e6); const c = num(conc_mg_per_ml, "Concentration", 0.0001, 1000, " mg/mL");
    const w = String(dose_unit).endsWith("kg/min") || String(dose_unit).endsWith("kg/h") ? num(weight_kg, "Weight", 0.3, 350, " kg") : 0;
    const m: Record<string, number> = { "mg/h": d, "mcg/min": (d * 60) / 1000, "mcg/kg/min": (d * w * 60) / 1000, "mg/kg/h": d * w };
    if (!(dose_unit in m)) throw new CalcError("dose_unit must be one of mg/h, mcg/min, mcg/kg/min, mg/kg/h");
    const mg = m[dose_unit];
    return { result: { drug_mg_per_h: r(mg, 3), rate_ml_per_h: r(mg / c, 2) }, unit: "mL/h", formula: "Rate (mL/h) = dose (mg/h) ÷ concentration (mg/mL); mcg/kg/min → ×kg ×60 ÷1000",
      interpretation: `Set pump to ${r(mg / c, 2)} mL/h to deliver ${r(mg, 3)} mg/h.`, warnings: ["Independent double-check required for high-alert infusions (insulin, heparin, vasoactives, opioids)."] };
  },
  "drops-per-minute": ({ volume_ml, hours, drop_factor, minutes = 0 }) => {
    const v = num(volume_ml, "Volume", 1, 10000, " mL"); const df = num(drop_factor, "Drop factor", 10, 60, " drops/mL"); const t = num(hours, "Hours", 0, 240) * 60 + num(minutes, "Minutes", 0, 59);
    if (t <= 0) throw new CalcError("Infusion duration must be greater than zero");
    const x = (v * df) / t;
    return { result: { drops_per_min: r(x, 1), rounded: Math.round(x) }, unit: "drops/min", formula: "Drops/min = volume (mL) × drop factor (drops/mL) ÷ time (min)", interpretation: `Set the drip to ≈${Math.round(x)} drops/min.`,
      warnings: ["Standard sets: 20 drops/mL (macro, commonly) or 60 drops/mL (micro/paediatric). Check the set's packaging."] };
  },
  "paediatric-dose": ({ weight_kg, mg_per_kg, doses_per_day = 1, max_single_mg, max_daily_mg, per = "dose", conc_mg_per_ml, age_years }) => {
    const w = num(weight_kg, "Weight", 0.4, 150, " kg"); const mk = num(mg_per_kg, "Dose", 0.001, 1000, " mg/kg"); const n = Math.trunc(num(doses_per_day, "Doses per day", 1, 12));
    if (per !== "dose" && per !== "day") throw new CalcError("per must be 'dose' or 'day'");
    if (age_years !== undefined && age_years !== null && age_years !== "") {
      const a = num(age_years, "Age", 0, 18, " y");
      if (a < 1 && w > 15) throw new CalcError("Weight is implausibly high for an infant under 1 year; check the entry");
      if (a >= 12 && w < 15) throw new CalcError("Weight is implausibly low for age ≥12 years; check the entry");
    }
    let single = per === "dose" ? mk * w : (mk * w) / n; let capped = false;
    const has = (x: any) => x !== undefined && x !== null && x !== "";
    if (has(max_single_mg)) { const ms = num(max_single_mg, "Maximum single dose", 0.001, 1e5, " mg"); if (single > ms) { single = ms; capped = true; } }
    let daily = single * n;
    if (has(max_daily_mg)) { const md = num(max_daily_mg, "Maximum daily dose", 0.001, 1e6, " mg"); if (daily > md) { daily = md; single = md / n; capped = true; } }
    const res: Record<string, any> = { dose_mg: r(single, 2), daily_mg: r(daily, 2), capped_at_maximum: capped };
    if (has(conc_mg_per_ml)) res.volume_ml_per_dose = r(single / num(conc_mg_per_ml, "Concentration", 0.001, 1000, " mg/mL"), 2);
    const warns = capped ? ["Calculated dose exceeded the stated maximum and was capped."] : [];
    warns.push("Verify mg/kg against the current paediatric formulary for the exact indication, age and route; round to a measurable volume.");
    return { result: res, unit: "mg", formula: "Dose = mg/kg × weight (kg) [÷ doses per day if the mg/kg is a daily figure]; capped at stated maximum", interpretation: `${res.dose_mg} mg per dose, ${n}×/day = ${res.daily_mg} mg/day.`, warnings: warns };
  },
  "unit-conversion": ({ value, from_unit: f, to_unit: t, molar_mass }) => {
    const v = num(value, "Value", -1e12, 1e12); const mass: Record<string, number> = { kg: 1e6, g: 1e3, mg: 1, mcg: 1e-3, ug: 1e-3, ng: 1e-6 }; const vol: Record<string, number> = { L: 1000, mL: 1, dL: 100 };
    const pair = (a: string, b: string) => (f === a && t === b) || (f === b && t === a);
    let out: number;
    if (f in mass && t in mass) out = (v * mass[f]) / mass[t];
    else if (f in vol && t in vol) out = (v * vol[f]) / vol[t];
    else if (pair("lb", "kg")) out = f === "lb" ? v * 0.45359237 : v / 0.45359237;
    else if (pair("mg/dL creatinine", "umol/L creatinine")) out = f.startsWith("mg") ? v * 88.4 : v / 88.4;
    else if (pair("mg/dL glucose", "mmol/L glucose")) out = f.startsWith("mg") ? v / 18.016 : v * 18.016;
    else if (pair("C", "F")) out = f === "C" ? (v * 9) / 5 + 32 : ((v - 32) * 5) / 9;
    else if (pair("mg", "mmol")) { const mm = num(molar_mass, "Molar mass", 1, 5000, " g/mol"); out = f === "mg" ? v / mm : v * mm; }
    else throw new CalcError(`Conversion ${f} → ${t} is not supported`);
    const rounded = Number(out.toPrecision(6));
    return { result: { value: rounded }, unit: t, formula: `${f} → ${t}`, interpretation: `${v} ${f} = ${rounded} ${t}`, warnings: ["mg↔mmol needs the correct molar mass of the exact salt/form."] };
  },
  dilution: (i) => {
    const keys = ["c1", "v1", "c2", "v2"]; const miss = keys.filter((k) => i[k] === undefined || i[k] === null || i[k] === "");
    if (miss.length !== 1) throw new CalcError("Provide exactly three of C1, V1, C2, V2");
    const x: Record<string, number> = {}; for (const k of keys) if (!miss.includes(k)) x[k] = num(i[k], k.toUpperCase(), 1e-9, 1e9);
    if (miss[0] === "c1") x.c1 = (x.c2 * x.v2) / x.v1; if (miss[0] === "v1") x.v1 = (x.c2 * x.v2) / x.c1; if (miss[0] === "c2") x.c2 = (x.c1 * x.v1) / x.v2; if (miss[0] === "v2") x.v2 = (x.c1 * x.v1) / x.c2;
    const warns: string[] = [];
    if (x.c2 > x.c1 * (1 + 1e-9)) warns.push("Final concentration is higher than the stock: this is a concentration, not a dilution — check inputs.");
    if (x.v1 > x.v2 * (1 + 1e-9)) warns.push("Stock volume exceeds final volume — impossible for a dilution; check inputs.");
    const res = { c1: r(x.c1, 4), v1: r(x.v1, 4), c2: r(x.c2, 4), v2: r(x.v2, 4), diluent_to_add: r(x.v2 - x.v1, 4) };
    return { result: res, unit: "same units as inputs", formula: "C₁V₁ = C₂V₂", interpretation: `Take ${res.v1} of stock and make up to ${res.v2} (add ${res.diluent_to_add} diluent).`, warnings: warns };
  },
  "percentage-strength": ({ kind, percent, amount, total }) => {
    if (!["w/v", "w/w", "v/v"].includes(kind)) throw new CalcError("kind must be w/v, w/w or v/v");
    const has = (v: any) => v !== undefined && v !== null && v !== "";
    const t = has(total) ? num(total, "Total quantity", 1e-6, 1e9) : null;
    if (has(percent) && t !== null) { const p = num(percent, "Percentage", 0, 100, " %"); const s = (p * t) / 100;
      return { result: { solute: r(s, 4), mg_per_ml: kind === "w/v" ? r(p * 10, 3) : null, percent: p }, unit: "g (or mL for v/v) of solute", formula: `${kind}: solute = % × total ÷ 100 (1 % w/v = 10 mg/mL)`, interpretation: `${p}% ${kind} in ${t} contains ${r(s, 4)} of solute.`, warnings: [] }; }
    if (has(amount) && t !== null) { const a = num(amount, "Amount", 0, 1e9); if (a > t) throw new CalcError("Amount of solute cannot exceed the total quantity"); const p = (a / t) * 100;
      return { result: { percent: r(p, 4), mg_per_ml: kind === "w/v" ? r(p * 10, 3) : null }, unit: `% ${kind}`, formula: `% ${kind} = solute ÷ total × 100`, interpretation: `${r(p, 4)}% ${kind}.`, warnings: [] }; }
    throw new CalcError("Provide (percent and total) or (amount and total)");
  },
  alligation: ({ high, low, target }) => {
    const h = num(high, "Higher strength", 0, 1e6), l = num(low, "Lower strength", 0, 1e6), t = num(target, "Desired strength", 0, 1e6);
    if (!(l < t && t < h)) throw new CalcError("Desired strength must lie strictly between the lower and higher strengths");
    const ph = t - l, pl = h - t, tot = ph + pl;
    return { result: { parts_high: r(ph, 4), parts_low: r(pl, 4), total_parts: r(tot, 4), fraction_high: r(ph / tot, 4), fraction_low: r(pl / tot, 4) }, unit: "parts", formula: "Alligation alternate: parts of high = target − low; parts of low = high − target",
      interpretation: `Mix ${r(ph, 4)} parts of the ${h} strength with ${r(pl, 4)} parts of the ${l} strength.`, warnings: [] };
  },
  bsa: ({ weight_kg, height_cm }) => {
    const w = num(weight_kg, "Weight", 0.4, 350, " kg"), h = num(height_cm, "Height", 30, 230, " cm"); const b = Math.sqrt((w * h) / 3600);
    return { result: { bsa_m2: r(b, 2) }, unit: "m²", formula: "Mosteller: BSA = √(height cm × weight kg ÷ 3600)", interpretation: `BSA ${r(b, 2)} m².`, warnings: ["Cytotoxic dosing: follow protocol capping rules."] };
  },
  "maintenance-fluids": ({ weight_kg }) => {
    const w = num(weight_kg, "Weight", 2, 150, " kg"); const d = 100 * Math.min(w, 10) + 50 * Math.max(0, Math.min(w, 20) - 10) + 20 * Math.max(0, w - 20);
    return { result: { ml_per_day: r(d, 0), ml_per_hour: r(d / 24, 1) }, unit: "mL", formula: "Holliday–Segar: 100 mL/kg for first 10 kg + 50 mL/kg for next 10 kg + 20 mL/kg thereafter (per day)", interpretation: `Maintenance ≈ ${r(d, 0)} mL/day (${r(d / 24, 1)} mL/h).`,
      warnings: ["Maintenance only: add deficit/ongoing losses; not for neonates <2 weeks or specific conditions (e.g. DKA, cardiac/renal disease)."] };
  },
  parkland: ({ weight_kg, tbsa_percent, hours_since_burn = 0 }) => {
    const w = num(weight_kg, "Weight", 5, 350, " kg"), p = num(tbsa_percent, "TBSA burned", 1, 100, " %"), ht = num(hours_since_burn, "Hours since burn", 0, 24);
    const total = 4 * w * p, first = total / 2; const rate1 = ht < 8 ? first / Math.max(8 - ht, 1) : null;
    return { result: { total_24h_ml: r(total, 0), first_8h_ml: r(first, 0), next_16h_ml: r(total - first, 0), first_8h_rate_ml_per_h_remaining: rate1 === null ? null : r(rate1, 0) }, unit: "mL Ringer's lactate", formula: "Parkland: 4 mL × weight (kg) × %TBSA over 24 h from time of burn; half in the first 8 h",
      interpretation: `Total ${r(total, 0)} mL/24 h; titrate to urine output (≈0.5 mL/kg/h adults).`, warnings: ["Starting estimate only — titrate to response. Count only partial- and full-thickness burns. Children need maintenance fluid in addition."] };
  },
  edd: ({ lmp_iso }) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(lmp_iso))) throw new CalcError("LMP must be a date in YYYY-MM-DD format");
    const d = new Date(`${lmp_iso}T00:00:00Z`); if (Number.isNaN(d.getTime())) throw new CalcError("LMP must be a date in YYYY-MM-DD format");
    d.setUTCDate(d.getUTCDate() + 280); const edd = d.toISOString().slice(0, 10);
    return { result: { edd }, unit: "date", formula: "Naegele's rule: LMP + 280 days (assumes a regular 28-day cycle)", interpretation: `Estimated date of delivery ${edd}.`, warnings: ["Confirm with early ultrasound dating when available."] };
  },
};
