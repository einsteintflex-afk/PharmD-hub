"""Clinical calculators. Pure functions; every input is range-checked so implausible values
raise CalcError instead of silently producing misleading output. Mirrored in the frontend
(src/lib/calculators.ts) and both are tested against shared/calculator_vectors.json."""
import math


class CalcError(ValueError):
    pass


def _num(v, name, lo, hi, unit=""):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise CalcError(f"{name} must be a number")
    if math.isnan(x) or math.isinf(x):
        raise CalcError(f"{name} must be a finite number")
    if x < lo or x > hi:
        raise CalcError(f"{name} {x:g}{unit} is outside the plausible range ({lo:g}-{hi:g}{unit})")
    return x


def _sex(v):
    v = str(v).lower()
    if v not in ("male", "female"):
        raise CalcError("sex must be 'male' or 'female'")
    return v


def _r(x, n=2):
    return round(x + 0.0, n)


def scr_to_mgdl(scr, unit):
    if unit == "umol/L":
        s = _num(scr, "Serum creatinine", 20, 3000, " µmol/L")
        return s / 88.4
    if unit == "mg/dL":
        return _num(scr, "Serum creatinine", 0.2, 30, " mg/dL")
    raise CalcError("scr_unit must be 'umol/L' or 'mg/dL'")


def ibw(sex, height_cm):
    sex = _sex(sex)
    h = _num(height_cm, "Height", 100, 230, " cm")
    inches = h / 2.54
    base = 50 if sex == "male" else 45.5
    return base + 2.3 * max(0.0, inches - 60)


def cockcroft_gault(age, sex, weight_kg, scr, scr_unit="umol/L", height_cm=None):
    age = _num(age, "Age", 18, 120, " y")
    sex = _sex(sex)
    wt = _num(weight_kg, "Weight", 20, 350, " kg")
    mg = scr_to_mgdl(scr, scr_unit)
    f = lambda w: (140 - age) * w / (72 * mg) * (0.85 if sex == "female" else 1)
    out = {"crcl_actual_ml_min": _r(f(wt), 1), "weight_used_kg": wt}
    warns = ["Cockcroft-Gault is not validated in age <18, pregnancy, unstable creatinine (AKI), extreme body size or amputees."]
    if height_cm is not None:
        i = ibw(sex, height_cm)
        out["ibw_kg"] = _r(i, 1)
        out["crcl_ibw_ml_min"] = _r(f(min(i, wt)), 1)
        adj = i + 0.4 * (wt - i)
        out["adjbw_kg"] = _r(adj, 1)
        out["crcl_adjbw_ml_min"] = _r(f(adj), 1)
        if wt > 1.2 * i:
            warns.append("Actual weight >120% of IBW: use adjusted body weight (shown) for most drugs.")
    c = out["crcl_actual_ml_min"]
    band = "≥90 (normal)" if c >= 90 else "60-89 (mildly reduced)" if c >= 60 else "30-59 (moderately reduced)" if c >= 30 else "15-29 (severely reduced)" if c >= 15 else "<15 (kidney failure range)"
    out["band"] = band
    return {"result": out, "unit": "mL/min", "formula": "CrCl = (140 − age) × weight(kg) × [0.85 if female] / (72 × SCr mg/dL)  (SCr µmol/L ÷ 88.4 = mg/dL)",
            "interpretation": f"Estimated creatinine clearance {c} mL/min — band {band}. Use the weight convention stated in each drug's labelling.",
            "warnings": warns}


def ckd_epi_2021(age, sex, scr, scr_unit="umol/L"):
    age = _num(age, "Age", 18, 120, " y")
    sex = _sex(sex)
    mg = scr_to_mgdl(scr, scr_unit)
    k, a = (0.7, -0.241) if sex == "female" else (0.9, -0.302)
    egfr = 142 * min(mg / k, 1) ** a * max(mg / k, 1) ** -1.200 * 0.9938 ** age * (1.012 if sex == "female" else 1)
    g = "G1" if egfr >= 90 else "G2" if egfr >= 60 else "G3a" if egfr >= 45 else "G3b" if egfr >= 30 else "G4" if egfr >= 15 else "G5"
    return {"result": {"egfr_ml_min_1_73m2": _r(egfr, 1), "gfr_category": g}, "unit": "mL/min/1.73 m²",
            "formula": "CKD-EPI 2021 (race-free): 142 × min(SCr/κ,1)^α × max(SCr/κ,1)^−1.200 × 0.9938^age × 1.012 [if female]; κ=0.7 (F)/0.9 (M); α=−0.241 (F)/−0.302 (M); SCr in mg/dL",
            "interpretation": f"eGFR {_r(egfr, 1)} mL/min/1.73 m² = KDIGO category {g}. Staging CKD requires persistence >3 months plus albuminuria assessment.",
            "warnings": ["Indexed to 1.73 m² body surface area; not for drug dosing in extremes of body size (use CrCl or de-indexed eGFR).",
                         "Not valid in AKI, pregnancy, age <18, or conditions altering muscle mass. Equation derived mainly in non-African populations; validation in West Africa is limited."]}


def bmi(weight_kg, height_cm):
    w = _num(weight_kg, "Weight", 2, 350, " kg")
    h = _num(height_cm, "Height", 50, 230, " cm")
    b = w / (h / 100) ** 2
    cat = "Underweight (<18.5)" if b < 18.5 else "Normal (18.5-24.9)" if b < 25 else "Overweight (25-29.9)" if b < 30 else "Obesity class I (30-34.9)" if b < 35 else "Obesity class II (35-39.9)" if b < 40 else "Obesity class III (≥40)"
    return {"result": {"bmi": _r(b, 1), "category": cat}, "unit": "kg/m²", "formula": "BMI = weight(kg) / height(m)²",
            "interpretation": f"BMI {_r(b, 1)} kg/m²: {cat} (WHO adult categories).",
            "warnings": ["Adult categories only; use growth charts for children. BMI does not distinguish fat from muscle; some populations need lower thresholds."]}


def ideal_body_weight(sex, height_cm, weight_kg=None):
    i = ibw(sex, height_cm)
    res = {"ibw_kg": _r(i, 1)}
    if weight_kg is not None:
        w = _num(weight_kg, "Weight", 20, 350, " kg")
        res["adjbw_kg"] = _r(i + 0.4 * (w - i), 1)
        res["percent_of_ibw"] = _r(w / i * 100, 0)
    return {"result": res, "unit": "kg", "formula": "Devine: IBW = 50 (M) or 45.5 (F) + 2.3 kg per inch over 60 in; AdjBW = IBW + 0.4 × (actual − IBW)",
            "interpretation": f"Ideal body weight {res['ibw_kg']} kg.", "warnings": ["Height <152 cm (60 in) gives the base value only; formula is not valid for children."]}


def corrected_calcium(calcium, albumin, unit="mg/dL"):
    if unit == "mg/dL":
        ca = _num(calcium, "Calcium", 4, 20, " mg/dL")
        alb = _num(albumin, "Albumin", 1, 6, " g/dL")
        corr = ca + 0.8 * (4.0 - alb)
        lo, hi, u = 8.5, 10.5, "mg/dL"
        formula = "Corrected Ca (mg/dL) = measured Ca + 0.8 × (4.0 − albumin g/dL)"
    elif unit == "mmol/L":
        ca = _num(calcium, "Calcium", 1, 5, " mmol/L")
        alb = _num(albumin, "Albumin", 10, 60, " g/L")
        corr = ca + 0.02 * (40 - alb)
        lo, hi, u = 2.12, 2.62, "mmol/L"
        formula = "Corrected Ca (mmol/L) = measured Ca + 0.02 × (40 − albumin g/L)"
    else:
        raise CalcError("unit must be 'mg/dL' or 'mmol/L'")
    st = "Low" if corr < lo else "High" if corr > hi else "Within reference range"
    return {"result": {"corrected_calcium": _r(corr, 2), "status": st}, "unit": u, "formula": formula,
            "interpretation": f"Corrected calcium {_r(corr, 2)} {u} ({st}; typical reference {lo}-{hi} {u}, laboratory ranges vary).",
            "warnings": ["Correction is unreliable in critical illness, acidosis and severe hypoalbuminaemia; measure ionised calcium when it matters."]}


def anion_gap(na, cl, hco3, k=None, albumin_g_dl=None):
    n = _num(na, "Sodium", 100, 180, " mmol/L")
    c = _num(cl, "Chloride", 60, 140, " mmol/L")
    h = _num(hco3, "Bicarbonate", 2, 50, " mmol/L")
    ag = n - (c + h)
    res = {"anion_gap": _r(ag, 1)}
    if k is not None:
        res["anion_gap_with_k"] = _r(ag + _num(k, "Potassium", 1.5, 9, " mmol/L"), 1)
    if albumin_g_dl is not None:
        res["albumin_corrected_ag"] = _r(ag + 2.5 * (4.4 - _num(albumin_g_dl, "Albumin", 1, 6, " g/dL")), 1)
    interp = "Raised (>12): consider MUDPILES-type causes (e.g. lactate, ketones, uraemia, toxins)." if ag > 12 else "Low (<4): consider hypoalbuminaemia or lab error." if ag < 4 else "Within typical range (≈4-12)."
    return {"result": res, "unit": "mmol/L", "formula": "AG = Na⁺ − (Cl⁻ + HCO₃⁻)  (corrected AG = AG + 2.5 × (4.4 − albumin g/dL))",
            "interpretation": f"Anion gap {_r(ag, 1)} mmol/L. {interp}", "warnings": ["Reference ranges depend on the analyser; use your laboratory's range."]}


def iv_rate(volume_ml, hours, minutes=0):
    v = _num(volume_ml, "Volume", 1, 10000, " mL")
    t = _num(hours, "Hours", 0, 240) + _num(minutes, "Minutes", 0, 59) / 60
    if t <= 0:
        raise CalcError("Infusion duration must be greater than zero")
    r = v / t
    return {"result": {"rate_ml_per_h": _r(r, 1)}, "unit": "mL/h", "formula": "Rate (mL/h) = volume (mL) ÷ time (h)",
            "interpretation": f"Run at {_r(r, 1)} mL/h.", "warnings": ["Check pump limits and drug-specific maximum infusion rates."]}


def iv_dose_rate(dose, dose_unit, weight_kg, conc_mg_per_ml):
    """dose_unit: mg/h | mcg/min | mcg/kg/min | mg/kg/h"""
    d = _num(dose, "Dose", 0, 1e6)
    c = _num(conc_mg_per_ml, "Concentration", 0.0001, 1000, " mg/mL")
    w = _num(weight_kg, "Weight", 0.3, 350, " kg") if dose_unit.endswith("kg/min") or dose_unit.endswith("kg/h") else 0
    mg_h = {"mg/h": d, "mcg/min": d * 60 / 1000, "mcg/kg/min": d * w * 60 / 1000, "mg/kg/h": d * w}.get(dose_unit)
    if mg_h is None:
        raise CalcError("dose_unit must be one of mg/h, mcg/min, mcg/kg/min, mg/kg/h")
    return {"result": {"drug_mg_per_h": _r(mg_h, 3), "rate_ml_per_h": _r(mg_h / c, 2)}, "unit": "mL/h",
            "formula": "Rate (mL/h) = dose (mg/h) ÷ concentration (mg/mL); mcg/kg/min → ×kg ×60 ÷1000",
            "interpretation": f"Set pump to {_r(mg_h / c, 2)} mL/h to deliver {_r(mg_h, 3)} mg/h.",
            "warnings": ["Independent double-check required for high-alert infusions (insulin, heparin, vasoactives, opioids)."]}


def drops_per_minute(volume_ml, hours, drop_factor, minutes=0):
    v = _num(volume_ml, "Volume", 1, 10000, " mL")
    df = _num(drop_factor, "Drop factor", 10, 60, " drops/mL")
    t = (_num(hours, "Hours", 0, 240) * 60 + _num(minutes, "Minutes", 0, 59))
    if t <= 0:
        raise CalcError("Infusion duration must be greater than zero")
    dpm = v * df / t
    return {"result": {"drops_per_min": _r(dpm, 1), "rounded": round(dpm)}, "unit": "drops/min",
            "formula": "Drops/min = volume (mL) × drop factor (drops/mL) ÷ time (min)",
            "interpretation": f"Set the drip to ≈{round(dpm)} drops/min.", "warnings": ["Standard sets: 20 drops/mL (macro, commonly) or 60 drops/mL (micro/paediatric). Check the set's packaging."]}


def paediatric_dose(weight_kg, mg_per_kg, doses_per_day=1, max_single_mg=None, max_daily_mg=None, per="dose", conc_mg_per_ml=None, age_years=None):
    w = _num(weight_kg, "Weight", 0.4, 150, " kg")
    mk = _num(mg_per_kg, "Dose", 0.001, 1000, " mg/kg")
    n = int(_num(doses_per_day, "Doses per day", 1, 12))
    if per not in ("dose", "day"):
        raise CalcError("per must be 'dose' or 'day'")
    warns = []
    if age_years is not None:
        a = _num(age_years, "Age", 0, 18, " y")
        if a < 1 and w > 15:
            raise CalcError("Weight is implausibly high for an infant under 1 year; check the entry")
        if a >= 12 and w < 15:
            raise CalcError("Weight is implausibly low for age ≥12 years; check the entry")
    single = mk * w if per == "dose" else mk * w / n
    capped = False
    if max_single_mg is not None:
        ms = _num(max_single_mg, "Maximum single dose", 0.001, 1e5, " mg")
        if single > ms:
            single, capped = ms, True
    daily = single * n
    if max_daily_mg is not None:
        md = _num(max_daily_mg, "Maximum daily dose", 0.001, 1e6, " mg")
        if daily > md:
            daily, single, capped = md, md / n, True
    res = {"dose_mg": _r(single, 2), "daily_mg": _r(daily, 2), "capped_at_maximum": capped}
    if conc_mg_per_ml:
        res["volume_ml_per_dose"] = _r(single / _num(conc_mg_per_ml, "Concentration", 0.001, 1000, " mg/mL"), 2)
    if capped:
        warns.append("Calculated dose exceeded the stated maximum and was capped.")
    warns.append("Verify mg/kg against the current paediatric formulary for the exact indication, age and route; round to a measurable volume.")
    return {"result": res, "unit": "mg", "formula": "Dose = mg/kg × weight (kg) [÷ doses per day if the mg/kg is a daily figure]; capped at stated maximum",
            "interpretation": f"{res['dose_mg']} mg per dose, {n}×/day = {res['daily_mg']} mg/day.", "warnings": warns}


_MASS = {"kg": 1e6, "g": 1e3, "mg": 1.0, "mcg": 1e-3, "ug": 1e-3, "ng": 1e-6}
_VOL = {"L": 1000.0, "mL": 1.0, "dL": 100.0}


def convert_units(value, from_unit, to_unit, molar_mass=None):
    v = _num(value, "Value", -1e12, 1e12)
    f, t = from_unit, to_unit
    if f in _MASS and t in _MASS:
        out = v * _MASS[f] / _MASS[t]
    elif f in _VOL and t in _VOL:
        out = v * _VOL[f] / _VOL[t]
    elif {f, t} == {"lb", "kg"}:
        out = v * 0.45359237 if f == "lb" else v / 0.45359237
    elif {f, t} == {"mg/dL creatinine", "umol/L creatinine"}:
        out = v * 88.4 if f.startswith("mg") else v / 88.4
    elif {f, t} == {"mg/dL glucose", "mmol/L glucose"}:
        out = v / 18.016 if f.startswith("mg") else v * 18.016
    elif {f, t} == {"C", "F"}:
        out = v * 9 / 5 + 32 if f == "C" else (v - 32) * 5 / 9
    elif {f, t} == {"mg", "mmol"} or {f, t} == {"mmol", "mg"}:
        mm = _num(molar_mass, "Molar mass", 1, 5000, " g/mol")
        out = v / mm if f == "mg" else v * mm
    else:
        raise CalcError(f"Conversion {f} → {t} is not supported")
    return {"result": {"value": float(f"{out:.6g}")}, "unit": t, "formula": f"{f} → {t}",
            "interpretation": f"{v:g} {f} = {out:.6g} {t}", "warnings": ["mg↔mmol needs the correct molar mass of the exact salt/form."]}


def dilution(c1=None, v1=None, c2=None, v2=None):
    """C1V1 = C2V2: supply any three, solve the fourth."""
    vals = {"c1": c1, "v1": v1, "c2": c2, "v2": v2}
    missing = [k for k, x in vals.items() if x in (None, "")]
    if len(missing) != 1:
        raise CalcError("Provide exactly three of C1, V1, C2, V2")
    for k, x in vals.items():
        if x not in (None, ""):
            vals[k] = _num(x, k.upper(), 1e-9, 1e9)
    c1, v1, c2, v2 = vals["c1"], vals["v1"], vals["c2"], vals["v2"]
    if missing[0] == "c1": c1 = c2 * v2 / v1
    if missing[0] == "v1": v1 = c2 * v2 / c1
    if missing[0] == "c2": c2 = c1 * v1 / v2
    if missing[0] == "v2": v2 = c1 * v1 / c2
    warns = []
    if c2 > c1 * (1 + 1e-9):
        warns.append("Final concentration is higher than the stock: this is a concentration, not a dilution — check inputs.")
    if v1 > v2 * (1 + 1e-9):
        warns.append("Stock volume exceeds final volume — impossible for a dilution; check inputs.")
    res = {"c1": _r(c1, 4), "v1": _r(v1, 4), "c2": _r(c2, 4), "v2": _r(v2, 4), "diluent_to_add": _r(v2 - v1, 4)}
    return {"result": res, "unit": "same units as inputs", "formula": "C₁V₁ = C₂V₂",
            "interpretation": f"Take {res['v1']} of stock and make up to {res['v2']} (add {res['diluent_to_add']} diluent).", "warnings": warns}


def percentage_strength(kind, percent=None, amount=None, total=None):
    """w/v: % = g per 100 mL; w/w: g per 100 g; v/v: mL per 100 mL.
    Provide percent+total → amount of solute; or amount+total → percent."""
    if kind not in ("w/v", "w/w", "v/v"):
        raise CalcError("kind must be w/v, w/w or v/v")
    t = _num(total, "Total quantity", 1e-6, 1e9) if total not in (None, "") else None
    if percent not in (None, "") and t is not None:
        p = _num(percent, "Percentage", 0, 100, " %")
        solute = p * t / 100
        return {"result": {"solute": _r(solute, 4), "mg_per_ml": _r(p * 10, 3) if kind == "w/v" else None, "percent": p},
                "unit": "g (or mL for v/v) of solute", "formula": f"{kind}: solute = % × total ÷ 100 (1 % w/v = 10 mg/mL)",
                "interpretation": f"{p}% {kind} in {t:g} contains {_r(solute, 4)} of solute.", "warnings": []}
    if amount not in (None, "") and t is not None:
        a = _num(amount, "Amount", 0, 1e9)
        if a > t:
            raise CalcError("Amount of solute cannot exceed the total quantity")
        p = a / t * 100
        return {"result": {"percent": _r(p, 4), "mg_per_ml": _r(p * 10, 3) if kind == "w/v" else None}, "unit": f"% {kind}",
                "formula": f"% {kind} = solute ÷ total × 100", "interpretation": f"{_r(p, 4)}% {kind}.", "warnings": []}
    raise CalcError("Provide (percent and total) or (amount and total)")


def alligation(high, low, target):
    h = _num(high, "Higher strength", 0, 1e6)
    l = _num(low, "Lower strength", 0, 1e6)
    t = _num(target, "Desired strength", 0, 1e6)
    if not (l < t < h):
        raise CalcError("Desired strength must lie strictly between the lower and higher strengths")
    parts_h, parts_l = t - l, h - t
    tot = parts_h + parts_l
    return {"result": {"parts_high": _r(parts_h, 4), "parts_low": _r(parts_l, 4), "total_parts": _r(tot, 4),
                       "fraction_high": _r(parts_h / tot, 4), "fraction_low": _r(parts_l / tot, 4)}, "unit": "parts",
            "formula": "Alligation alternate: parts of high = target − low; parts of low = high − target",
            "interpretation": f"Mix {_r(parts_h, 4)} parts of the {h:g} strength with {_r(parts_l, 4)} parts of the {l:g} strength.", "warnings": []}


def crcl_band(crcl):
    c = _num(crcl, "Creatinine clearance", 0, 300, " mL/min")
    band = "≥90" if c >= 90 else "60-89" if c >= 60 else "30-59" if c >= 30 else "15-29" if c >= 15 else "<15"
    return band, c


def bsa(weight_kg, height_cm):
    w = _num(weight_kg, "Weight", 0.4, 350, " kg")
    h = _num(height_cm, "Height", 30, 230, " cm")
    b = math.sqrt(w * h / 3600)
    return {"result": {"bsa_m2": _r(b, 2)}, "unit": "m²", "formula": "Mosteller: BSA = √(height cm × weight kg ÷ 3600)",
            "interpretation": f"BSA {_r(b, 2)} m².", "warnings": ["Cytotoxic dosing: follow protocol capping rules."]}


def holliday_segar(weight_kg):
    w = _num(weight_kg, "Weight", 2, 150, " kg")
    ml_day = 100 * min(w, 10) + 50 * max(0, min(w, 20) - 10) + 20 * max(0, w - 20)
    return {"result": {"ml_per_day": _r(ml_day, 0), "ml_per_hour": _r(ml_day / 24, 1)}, "unit": "mL",
            "formula": "Holliday–Segar: 100 mL/kg for first 10 kg + 50 mL/kg for next 10 kg + 20 mL/kg thereafter (per day)",
            "interpretation": f"Maintenance ≈ {_r(ml_day, 0)} mL/day ({_r(ml_day / 24, 1)} mL/h).",
            "warnings": ["Maintenance only: add deficit/ongoing losses; not for neonates <2 weeks or specific conditions (e.g. DKA, cardiac/renal disease)."]}


def parkland(weight_kg, tbsa_percent, hours_since_burn=0):
    w = _num(weight_kg, "Weight", 5, 350, " kg")
    p = _num(tbsa_percent, "TBSA burned", 1, 100, " %")
    ht = _num(hours_since_burn, "Hours since burn", 0, 24)
    total = 4 * w * p
    first8 = total / 2
    rate1 = first8 / max(8 - ht, 1) if ht < 8 else None
    return {"result": {"total_24h_ml": _r(total, 0), "first_8h_ml": _r(first8, 0), "next_16h_ml": _r(total - first8, 0),
                       "first_8h_rate_ml_per_h_remaining": _r(rate1, 0) if rate1 else None}, "unit": "mL Ringer's lactate",
            "formula": "Parkland: 4 mL × weight (kg) × %TBSA over 24 h from time of burn; half in the first 8 h",
            "interpretation": f"Total {_r(total, 0)} mL/24 h; titrate to urine output (≈0.5 mL/kg/h adults).",
            "warnings": ["Starting estimate only — titrate to response. Count only partial- and full-thickness burns. Children need maintenance fluid in addition."]}


def edd_naegele(lmp_iso):
    from datetime import date, timedelta
    try:
        d = date.fromisoformat(lmp_iso)
    except Exception:
        raise CalcError("LMP must be a date in YYYY-MM-DD format")
    edd = d + timedelta(days=280)
    return {"result": {"edd": edd.isoformat()}, "unit": "date", "formula": "Naegele's rule: LMP + 280 days (assumes a regular 28-day cycle)",
            "interpretation": f"Estimated date of delivery {edd.isoformat()}.", "warnings": ["Confirm with early ultrasound dating when available."]}


def renal_dose_band(crcl, drug_renal_info):
    """Look up the curated renal-impairment entry from the drug monograph (admin-maintained).
    drug_renal_info: list of {"band": ">=60"|"30-59"|"15-29"|"<15", "advice": str}"""
    band, c = crcl_band(crcl)
    key = {"≥90": "≥60", "60-89": "≥60"}.get(band, band)
    for e in drug_renal_info or []:
        if e.get("band") in (key, band):
            return {"result": {"crcl": c, "band": band, "advice": e["advice"]}, "unit": "", "formula": "Band lookup from the curated drug monograph",
                    "interpretation": e["advice"], "warnings": ["Advice comes from the monograph's referenced renal-impairment entry; verify against current labelling."]}
    return {"result": {"crcl": c, "band": band, "advice": None}, "unit": "", "formula": "Band lookup",
            "interpretation": "No curated renal adjustment is recorded for this drug and band — consult the product labelling.",
            "warnings": ["Absence of an entry is NOT evidence that no adjustment is needed."]}


REGISTRY = {
    "cockcroft-gault": cockcroft_gault, "egfr": ckd_epi_2021, "bmi": bmi, "ibw": ideal_body_weight,
    "corrected-calcium": corrected_calcium, "anion-gap": anion_gap, "iv-rate": iv_rate, "iv-dose-rate": iv_dose_rate,
    "drops-per-minute": drops_per_minute, "paediatric-dose": paediatric_dose, "unit-conversion": convert_units,
    "dilution": dilution, "percentage-strength": percentage_strength, "alligation": alligation, "bsa": bsa,
    "maintenance-fluids": holliday_segar, "parkland": parkland, "edd": edd_naegele,
}
