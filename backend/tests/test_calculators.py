import json
import math
from pathlib import Path
import pytest
from app.services import calculators as C
from conftest import make_user, login

V = json.loads((Path(__file__).resolve().parents[2] / "shared" / "calculator_vectors.json").read_text())


def dig(obj, path):
    for p in path.split("."):
        obj = obj[p]
    return obj


@pytest.mark.parametrize("case", V["cases"], ids=lambda c: f'{c["calc"]}:{c["path"]}:{c["expected"]}')
def test_verified_vectors(case):
    out = C.REGISTRY[case["calc"]](**case["input"])
    got = dig(out, case["path"])
    if isinstance(case["expected"], str):
        assert got == case["expected"]
    else:
        assert math.isclose(got, case["expected"], abs_tol=case["tol"]), (got, case["expected"])
    # every calculator must explain itself
    assert out["formula"] and out["interpretation"] and "warnings" in out and "unit" in out


@pytest.mark.parametrize("case", V["invalid"], ids=lambda c: f'{c["calc"]}:{list(c["input"].items())[:3]}')
def test_invalid_inputs_rejected_not_silently_computed(case):
    with pytest.raises(C.CalcError):
        C.REGISTRY[case["calc"]](**case["input"])


def test_boundaries_cockcroft_gault():
    ok = dict(sex="male", weight_kg=70, scr=100, scr_unit="umol/L")
    assert C.cockcroft_gault(age=18, **ok)["result"]["crcl_actual_ml_min"] > C.cockcroft_gault(age=120, **ok)["result"]["crcl_actual_ml_min"]
    with pytest.raises(C.CalcError):
        C.cockcroft_gault(age=17.9, **ok)
    with pytest.raises(C.CalcError):
        C.cockcroft_gault(age=121, **ok)
    C.cockcroft_gault(age=40, sex="male", weight_kg=20, scr=20, scr_unit="umol/L")  # lower bounds accepted
    with pytest.raises(C.CalcError):
        C.cockcroft_gault(age=40, sex="male", weight_kg=19.9, scr=100, scr_unit="umol/L")


def test_cockcroft_gault_sex_factor_and_unit_equivalence():
    m = C.cockcroft_gault(60, "male", 70, 100, "umol/L")["result"]["crcl_actual_ml_min"]
    f = C.cockcroft_gault(60, "female", 70, 100, "umol/L")["result"]["crcl_actual_ml_min"]
    assert math.isclose(f / m, 0.85, rel_tol=3e-3)
    mg = C.cockcroft_gault(60, "male", 70, 100 / 88.4, "mg/dL")["result"]["crcl_actual_ml_min"]
    assert math.isclose(m, mg, abs_tol=0.11)


def test_cockcroft_gault_obesity_adds_adjusted_weight_and_warning():
    r = C.cockcroft_gault(50, "male", 140, 90, "umol/L", height_cm=170)
    assert r["result"]["ibw_kg"] == 65.9 and r["result"]["adjbw_kg"] == 95.6
    assert any("adjusted body weight" in w for w in r["warnings"])


def test_egfr_sex_and_age_trends_and_stage():
    a = C.ckd_epi_2021(30, "male", 1.0, "mg/dL")["result"]["egfr_ml_min_1_73m2"]
    b = C.ckd_epi_2021(80, "male", 1.0, "mg/dL")["result"]["egfr_ml_min_1_73m2"]
    assert a > b
    assert C.ckd_epi_2021(60, "male", 4.0, "mg/dL")["result"]["gfr_category"] in ("G4", "G5")
    assert C.ckd_epi_2021(60, "male", 353.6, "umol/L")["result"]["egfr_ml_min_1_73m2"] == C.ckd_epi_2021(60, "male", 4.0, "mg/dL")["result"]["egfr_ml_min_1_73m2"]
    assert "limit" in " ".join(C.ckd_epi_2021(60, "male", 1.0, "mg/dL")["warnings"]).lower() or "not valid" in " ".join(C.ckd_epi_2021(60, "male", 1.0, "mg/dL")["warnings"]).lower()


@pytest.mark.parametrize("bmi_in,cat", [((50, 180), "Underweight"), ((70, 175), "Normal"), ((90, 175), "Overweight"), ((100, 175), "Obesity class I"), ((120, 175), "Obesity class II"), ((140, 170), "Obesity class III")])
def test_bmi_categories(bmi_in, cat):
    assert C.bmi(*bmi_in)["result"]["category"].startswith(cat)


def test_bmi_category_boundaries_exact():
    assert C.bmi(18.5 * 1.0, 100)["result"]["category"].startswith("Normal")  # 18.5 exactly = normal
    assert C.bmi(25 * 1.0, 100)["result"]["category"].startswith("Overweight")


def test_corrected_calcium_flags_status():
    assert C.corrected_calcium(1.9, 40, "mmol/L")["result"]["status"] == "Low"
    assert C.corrected_calcium(2.9, 40, "mmol/L")["result"]["status"] == "High"
    assert C.corrected_calcium(2.4, 40, "mmol/L")["result"]["status"].startswith("Within")


def test_anion_gap_optional_terms():
    r = C.anion_gap(140, 100, 24, k=4, albumin_g_dl=2.4)["result"]
    assert r["anion_gap"] == 16 and r["anion_gap_with_k"] == 20 and r["albumin_corrected_ag"] == 21.0


def test_iv_dose_rate_units():
    # 70 kg x 5 mcg/kg/min = 350 mcg/min = 21 mg/h ; at 1.6 mg/mL -> 13.125 mL/h
    r = C.iv_dose_rate(5, "mcg/kg/min", 70, 1.6)["result"]
    assert r["drug_mg_per_h"] == 21.0 and math.isclose(r["rate_ml_per_h"], 13.12, abs_tol=0.01)
    assert C.iv_dose_rate(10, "mg/h", 0, 2)["result"]["rate_ml_per_h"] == 5.0
    with pytest.raises(C.CalcError):
        C.iv_dose_rate(5, "furlongs", 70, 1)
    with pytest.raises(C.CalcError):
        C.iv_dose_rate(5, "mcg/kg/min", 0, 1)  # weight required


def test_paediatric_dose_daily_cap_and_volume():
    r = C.paediatric_dose(20, 50, 3, per="day", max_daily_mg=900, conc_mg_per_ml=50)["result"]
    assert r["daily_mg"] == 900 and r["capped_at_maximum"] and r["dose_mg"] == 300 and r["volume_ml_per_dose"] == 6.0
    r = C.paediatric_dose(10, 12.5, 4, conc_mg_per_ml=25)["result"]
    assert r["dose_mg"] == 125 and r["volume_ml_per_dose"] == 5.0 and not r["capped_at_maximum"]


def test_unit_conversion_roundtrip_and_unsupported():
    for f, t, v in [("g", "mg", 2.5), ("mg", "mcg", 0.25), ("kg", "g", 1.2), ("L", "mL", 0.5), ("lb", "kg", 150)]:
        there = C.convert_units(v, f, t)["result"]["value"]
        back = C.convert_units(there, t, f)["result"]["value"]
        assert math.isclose(back, v, rel_tol=1e-4)
    assert C.convert_units(1, "g", "mcg")["result"]["value"] == 1_000_000
    assert C.convert_units(1, "mmol", "mg", molar_mass=58.44)["result"]["value"] == 58.44
    with pytest.raises(C.CalcError):
        C.convert_units(1, "mg", "mmol")  # molar mass missing
    with pytest.raises(C.CalcError):
        C.convert_units(1, "kg", "mL")


def test_dilution_solves_each_variable_and_warns():
    assert C.dilution(c1=10, v1=20, v2=100)["result"]["c2"] == 2
    assert C.dilution(c1=10, v1=20, c2=2)["result"]["v2"] == 100
    assert C.dilution(v1=20, c2=2, v2=100)["result"]["c1"] == 10
    w = C.dilution(c1=1, v1=5, v2=10)  # c2 = 0.5
    assert w["result"]["c2"] == 0.5 and not w["warnings"]
    assert C.dilution(c1=1, c2=5, v2=10)["warnings"]  # final conc > stock


def test_percentage_strength_ratios():
    r = C.percentage_strength("w/v", percent=1, total=100)["result"]
    assert r["solute"] == 1 and r["mg_per_ml"] == 10
    with pytest.raises(C.CalcError):
        C.percentage_strength("w/v", amount=60, total=50)
    with pytest.raises(C.CalcError):
        C.percentage_strength("w/x", percent=1, total=1)


def test_renal_dose_band_lookup_requires_curated_data():
    adv = [{"band": "30-59", "advice": "Half dose"}]
    assert C.renal_dose_band(45, adv)["result"]["advice"] == "Half dose"
    r = C.renal_dose_band(10, adv)
    assert r["result"]["advice"] is None and "NOT evidence" in r["warnings"][0]
    with pytest.raises(C.CalcError):
        C.renal_dose_band(-5, adv)


def test_api_endpoints(client, student, seeded):
    _, h = student
    r = client.post("/api/calculators/cockcroft-gault", headers=h, json={"age": 65, "sex": "male", "weight_kg": 70, "scr": 120, "scr_unit": "umol/L"})
    assert r.status_code == 200 and math.isclose(r.json()["result"]["crcl_actual_ml_min"], 53.7, abs_tol=0.15)
    assert client.post("/api/calculators/cockcroft-gault", headers=h, json={"age": 5, "sex": "male", "weight_kg": 70, "scr": 120, "scr_unit": "umol/L"}).status_code == 422
    assert client.post("/api/calculators/cockcroft-gault", headers=h, json={"age": 65}).status_code == 422  # missing fields
    assert client.post("/api/calculators/cockcroft-gault", headers=h, json={"age": 65, "evil": 1, "sex": "male", "weight_kg": 70, "scr": 1, "scr_unit": "mg/dL"}).status_code == 422
    assert client.post("/api/calculators/nope", headers=h, json={}).status_code == 404
    names = client.get("/api/calculators", headers=h).json()
    assert {"cockcroft-gault", "egfr", "bmi", "ibw", "corrected-calcium", "anion-gap", "iv-rate", "drops-per-minute", "paediatric-dose",
            "unit-conversion", "dilution", "percentage-strength", "alligation"} <= set(names)
    r = client.post("/api/calculators/renal-dose/lookup", headers=h, json={"drug_slug": "metformin", "crcl": 20})
    assert r.json()["result"]["advice"] == "Contraindicated."
    r = client.post("/api/calculators/renal-dose/lookup", headers=h, json={"drug_slug": "warfarin", "crcl": 20}).json()
    assert r["result"]["advice"] is None
