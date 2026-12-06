"""Original examination-style practice questions (NOT past-paper material).
Past PASCO papers must be imported by an administrator who holds the rights (see admin import)."""
from ..services import calculators as C

PASCO, GPPQE = "pasco", "gppqe"
Q = []


def M(exam, cat, rot, diff, stem, opts, ans, expl, refs=None):
    Q.append(dict(exam=exam, qtype="mcq", stem=stem, options=opts, correct=[ans] if isinstance(ans, int) else ans, explanation=expl,
                  category=cat, rotation_slug=rot, difficulty=diff, references=refs or []))


IM, OB, CH, AE, SU, AC, MH = ("internal-medicine", "obstetrics-gynaecology", "child-health", "accident-emergency", "surgery", "ambulatory-care", "mental-health")
# ---------------------------------------------------------------- PASCO-style (original)
M(PASCO, "Cardiology", IM, "easy", "A 55-year-old man of African ancestry has newly diagnosed uncomplicated hypertension (BP 164/100 mmHg). Which initial regimen is MOST appropriate?",
  ["Atenolol alone", "Amlodipine plus a thiazide-like diuretic", "Lisinopril plus losartan", "Methyldopa alone"], 1, "CCBs and thiazide-like diuretics are most effective in people of African ancestry; dual ACEi+ARB is not recommended, and beta-blockers are not first-line.", ["ISH 2020 Global Hypertension Practice Guidelines"])
M(PASCO, "Cardiology", IM, "medium", "A patient on lisinopril develops a persistent dry cough. The best management is to:",
  ["Add codeine", "Switch to losartan", "Switch to enalapril", "Add salbutamol"], 1, "ACEi cough is a class effect due to bradykinin; ARBs do not cause it.", ["BNF: ACE inhibitors"])
M(PASCO, "Cardiology", IM, "medium", "Which drug combination carries the highest risk of hyperkalaemia?",
  ["Amlodipine + atorvastatin", "Lisinopril + spironolactone", "Furosemide + hydrochlorothiazide", "Bisoprolol + amlodipine"], 1, "ACE inhibitors and aldosterone antagonists both reduce potassium excretion.")
M(PASCO, "Endocrinology", IM, "easy", "Metformin is contraindicated when eGFR falls below:", ["60", "45", "30", "90"], 2, "Metformin is contraindicated at eGFR <30 mL/min/1.73 m²; dose-reduce at 30-45.", ["ADA Standards of Care"])
M(PASCO, "Endocrinology", IM, "medium", "Which statement about gliclazide is correct?", ["It does not cause hypoglycaemia", "It is a sulfonylurea that stimulates insulin release", "It is an SGLT2 inhibitor", "It is contraindicated in type 2 diabetes"], 1, "Sulfonylureas close beta-cell K-ATP channels, raising insulin secretion and hypoglycaemia risk.")
M(PASCO, "Endocrinology", IM, "hard", "A diabetic patient on glibenclamide is started on fluconazole and later presents with confusion and a glucose of 1.8 mmol/L. The mechanism is:",
  ["Fluconazole induces CYP3A4", "Fluconazole inhibits CYP2C9 metabolism of the sulfonylurea", "Fluconazole is a sulfonylurea", "Fluconazole stimulates glucagon"], 1, "Fluconazole inhibits CYP2C9, raising sulfonylurea levels and causing hypoglycaemia.")
M(PASCO, "Infectious diseases", IM, "easy", "A child (18 kg) with confirmed uncomplicated malaria is prescribed artemether-lumefantrine. How many tablets (20/120 mg) per dose?", ["1", "2", "3", "4"], 1, "15-<25 kg: 2 tablets per dose, twice daily for 3 days.", ["WHO malaria guidelines"])
M(PASCO, "Infectious diseases", IM, "medium", "Which statement about artemether-lumefantrine administration is correct?", ["Should be taken on an empty stomach", "Absorption of lumefantrine is improved with fatty food", "Single daily dose for 3 days", "Contraindicated in children"], 1, "Lumefantrine is lipophilic; fat increases absorption. Dosing is twice daily for 3 days.")
M(PASCO, "Infectious diseases", IM, "medium", "Which anti-TB drug is MOST associated with orange discolouration of urine and enzyme induction?", ["Isoniazid", "Rifampicin", "Pyrazinamide", "Ethambutol"], 1, "Rifampicin colours body fluids orange and induces CYP enzymes.")
M(PASCO, "Infectious diseases", IM, "medium", "Pyridoxine is co-prescribed with isoniazid to prevent:", ["Hepatitis", "Peripheral neuropathy", "Optic neuritis", "Hyperuricaemia"], 1, "Isoniazid depletes pyridoxine; supplementation reduces neuropathy.")
M(PASCO, "Respiratory medicine", IM, "easy", "The preferred reliever medicine in asthma is:", ["Montelukast", "Short-acting beta-2 agonist", "Oral prednisolone daily", "Theophylline"], 1, "Short-acting β2 agonists give rapid bronchodilation (GINA now prefers as-needed ICS-formoterol where available).", ["GINA report"])
M(PASCO, "Haematology", IM, "medium", "A patient on warfarin has INR 2.5 and starts rifampicin. The expected effect is:", ["Higher INR", "Lower INR", "No change", "Hypoglycaemia"], 1, "Rifampicin induces warfarin metabolism and lowers INR.")
M(PASCO, "Haematology", IM, "medium", "The therapeutic INR range for most indications of warfarin is:", ["1.0-1.5", "2.0-3.0", "3.5-4.5", "4.0-5.0"], 1, "Target INR is 2.0-3.0 for VTE and AF.")
M(PASCO, "Rheumatology", IM, "hard", "Methotrexate for rheumatoid arthritis should be dosed:", ["Daily", "Once weekly with folic acid", "Twice daily", "Monthly"], 1, "Daily dosing errors cause fatal toxicity: weekly with folic acid supplementation.")
M(PASCO, "Gastroenterology", IM, "medium", "Which PPI is preferred in a patient taking clopidogrel?", ["Omeprazole", "Esomeprazole", "Pantoprazole", "Lansoprazole at high dose"], 2, "Omeprazole/esomeprazole inhibit CYP2C19 and reduce clopidogrel activation.")
M(PASCO, "Hypertensive disorders of pregnancy", OB, "easy", "The drug of choice for preventing recurrent eclamptic seizures is:", ["Phenytoin", "Diazepam", "Magnesium sulphate", "Phenobarbital"], 2, "Magnesium sulphate is superior to diazepam and phenytoin.", ["WHO 2011 pre-eclampsia recommendations"])
M(PASCO, "Hypertensive disorders of pregnancy", OB, "medium", "Which is the antidote for magnesium sulphate toxicity?", ["Naloxone", "Calcium gluconate", "Protamine", "Atropine"], 1, "Calcium gluconate 1 g IV antagonises magnesium.")
M(PASCO, "Hypertensive disorders of pregnancy", OB, "medium", "Which antihypertensive is CONTRAINDICATED in pregnancy?", ["Labetalol", "Nifedipine", "Methyldopa", "Enalapril"], 3, "ACE inhibitors are fetotoxic.")
M(PASCO, "Obstetric emergencies", OB, "medium", "First-line uterotonic for prevention of postpartum haemorrhage in the third stage of labour is:", ["Misoprostol", "Oxytocin 10 IU IM", "Ergometrine", "Carboprost"], 1, "Oxytocin 10 IU IM/IV is recommended first-line by WHO.", ["WHO PPH recommendations"])
M(PASCO, "Obstetric emergencies", OB, "hard", "Ergometrine is contraindicated in:", ["Asthma", "Hypertension and pre-eclampsia", "Anaemia", "Diabetes"], 1, "Ergometrine causes vasoconstriction and can raise BP dangerously.")
M(PASCO, "Antenatal care", OB, "easy", "Daily low-dose aspirin for pre-eclampsia prevention in high-risk women is started from about:", ["6 weeks", "12-16 weeks", "28 weeks", "36 weeks"], 1, "Start from 12-16 weeks (before 20 weeks).")
M(PASCO, "Gynaecology", OB, "medium", "First-line treatment of uncomplicated vulvovaginal candidiasis in a non-pregnant woman is:", ["Single dose fluconazole 150 mg", "Metronidazole 2 g", "Doxycycline 100 mg", "Acyclovir"], 0, "Azoles (fluconazole 150 mg single dose or topical clotrimazole) are first line.")
M(PASCO, "Diarrhoeal diseases", CH, "easy", "The recommended zinc dose for a 3-month-old infant with diarrhoea is:", ["10 mg daily for 10-14 days", "20 mg daily for 10-14 days", "40 mg daily", "No zinc"], 0, "<6 months 10 mg/day; ≥6 months 20 mg/day, for 10-14 days.", ["WHO Pocket Book of Hospital Care for Children"])
M(PASCO, "Diarrhoeal diseases", CH, "medium", "A 12-kg child has some dehydration. ORS to be given over 4 hours is about:", ["300 mL", "600 mL", "900 mL", "1200 mL"], 2, "75 mL/kg × 12 = 900 mL.")
M(PASCO, "Paediatric dosing", CH, "medium", "A 15-kg child needs paracetamol 15 mg/kg per dose. The dose is:", ["150 mg", "225 mg", "300 mg", "450 mg"], 1, "15 × 15 = 225 mg.")
M(PASCO, "Immunisation", CH, "easy", "BCG vaccine is given to protect against:", ["Measles", "Tuberculosis", "Polio", "Pertussis"], 1, "BCG provides protection against severe forms of TB (e.g. TB meningitis) in children.")
M(PASCO, "Anaphylaxis", AE, "easy", "First-line drug in anaphylaxis is:", ["Hydrocortisone IV", "Adrenaline IM", "Chlorphenamine", "Salbutamol"], 1, "IM adrenaline into the anterolateral thigh is first-line and life-saving.", ["Resuscitation Council UK"])
M(PASCO, "Anaphylaxis", AE, "medium", "The IM adrenaline dose (1 mg/mL) for an adult with anaphylaxis is:", ["0.05 mL", "0.5 mL", "5 mL", "1 mL IV"], 1, "500 micrograms = 0.5 mL of 1:1000, repeated after 5 minutes if needed.")
M(PASCO, "Toxicology", AE, "medium", "The antidote for paracetamol overdose is:", ["Flumazenil", "N-acetylcysteine", "Naloxone", "Atropine"], 1, "NAC replenishes glutathione; most effective within 8-10 h.")
M(PASCO, "Toxicology", AE, "medium", "Organophosphate poisoning is treated with:", ["Naloxone", "Atropine", "Flumazenil", "Physostigmine"], 1, "Atropine counters muscarinic effects; pralidoxime may be added.")
M(PASCO, "Burns", AE, "hard", "Using the Parkland formula, a 70-kg adult with 20% TBSA burns needs how much Ringer's lactate in the first 24 hours?", ["2800 mL", "5600 mL", "1400 mL", "7000 mL"], 1, "4 mL × 70 kg × 20 = 5600 mL; half in first 8 hours.")
M(PASCO, "Surgical prophylaxis", SU, "medium", "Antibiotic prophylaxis for surgery should be given:", ["The night before", "Within 60 min before incision", "After closure", "For 5 postoperative days"], 1, "Timing before incision is critical; single dose usually enough.", ["WHO SSI guidelines"])
M(PASCO, "Surgical prophylaxis", SU, "medium", "Which agent provides anaerobic cover in colorectal surgery prophylaxis?", ["Cefazolin alone", "Metronidazole", "Gentamicin", "Fluconazole"], 1, "Metronidazole is added to cefazolin/cefuroxime for anaerobic cover.")
M(PASCO, "Thromboprophylaxis", SU, "medium", "Enoxaparin prophylaxis dose in a standard-risk surgical adult with normal renal function is typically:", ["20 mg SC 12-hourly", "40 mg SC once daily", "1 mg/kg 12-hourly", "100 mg daily"], 1, "40 mg SC once daily (20 mg if CrCl <30 per label).")
M(PASCO, "Ambulatory care", AC, "easy", "Which element is essential in medication reconciliation?", ["Compare all current medicines across care transitions", "Only list prescription medicines", "Only change doses", "Avoid asking the patient"], 0, "Reconciliation compares complete medicine lists, including OTC and herbal.")
M(PASCO, "Ambulatory care", AC, "medium", "A patient on warfarin buys over-the-counter ibuprofen. The pharmacist should:", ["Allow it", "Recommend paracetamol instead and explain bleeding risk", "Double the warfarin", "Take no action"], 1, "NSAIDs increase bleeding risk; paracetamol is the preferred analgesic.")
M(PASCO, "Mental health", MH, "easy", "First-line drug class for depression in primary care is:", ["Benzodiazepines", "SSRIs", "Antipsychotics", "Stimulants"], 1, "SSRIs have favourable safety and tolerability.", ["mhGAP"])
M(PASCO, "Mental health", MH, "medium", "Which combination risks serotonin syndrome?", ["Sertraline and tramadol", "Sertraline and paracetamol", "Amlodipine and sertraline", "Metformin and sertraline"], 0, "Both increase serotonergic activity.")
M(PASCO, "Mental health", MH, "hard", "Lithium toxicity is MOST likely to be precipitated by:", ["Hydrochlorothiazide", "Amlodipine", "Paracetamol", "Omeprazole"], 0, "Thiazides reduce renal lithium clearance (sodium depletion).")
M(PASCO, "Mental health", MH, "medium", "A key monitoring requirement for clozapine is:", ["Serum lithium", "Full blood count (neutrophils)", "INR", "Serum calcium"], 1, "Clozapine can cause agranulocytosis.")
M(PASCO, "Calculations", IM, "medium", "A 70-year-old man (60 kg) has serum creatinine 150 µmol/L. Cockcroft-Gault CrCl is closest to:", ["20 mL/min", "34 mL/min", "55 mL/min", "75 mL/min"], 1, "(140−70) × 60 × 1.23 ÷ 150 = 34.4 mL/min (equivalently 70 × 60 ÷ (72 × 1.697 mg/dL)).")

# ---------------------------------------------------------------- GPPQE (original)
LAWREF = "Statute text should be verified against the official gazetted version."
M(GPPQE, "Pharmacy law", None, "easy", "The Pharmacy Council in Ghana operates under which law?", ["Public Health Act, 2012 (Act 851)", "Health Professions Regulatory Bodies Act, 2013 (Act 857)", "Narcotics Control Commission Act, 2020 (Act 1019)", "Health Institutions and Facilities Act, 2011 (Act 829)"], 1, "Act 857 consolidated the health-professions regulatory bodies including the Pharmacy Council.", ["Health Professions Regulatory Bodies Act, 2013 (Act 857)", LAWREF])
M(GPPQE, "Pharmacy law", None, "easy", "The Food and Drugs Authority (FDA) of Ghana is established under:", ["Act 857", "Public Health Act, 2012 (Act 851)", "Act 1019", "Act 829"], 1, "Act 851 provides for the regulation of food, medicines and other products and establishes the FDA.", ["Public Health Act, 2012 (Act 851)", LAWREF])
M(GPPQE, "Pharmacy law", None, "easy", "The Narcotics Control Commission is established under:", ["Narcotics Control Commission Act, 2020 (Act 1019)", "Act 851", "Act 857", "Act 525"], 0, "Act 1019 established the Narcotics Control Commission.", ["Narcotics Control Commission Act, 2020 (Act 1019)", LAWREF])
M(GPPQE, "Pharmacy law", None, "medium", "Which Act established the Health Facilities Regulatory Agency (HeFRA)?", ["Act 829 (2011)", "Act 851 (2012)", "Act 852 (2012)", "Act 525 (1996)"], 0, "The Health Institutions and Facilities Act, 2011 (Act 829) created HeFRA.", ["Health Institutions and Facilities Act, 2011 (Act 829)", LAWREF])
M(GPPQE, "Pharmacy law", None, "medium", "The National Health Insurance Authority was established under the:", ["National Health Insurance Act, 2012 (Act 852)", "Act 857", "Act 829", "Act 1019"], 0, "Act 852 (2012) consolidated and replaced the original NHI Act 650.", ["National Health Insurance Act, 2012 (Act 852)", LAWREF])
M(GPPQE, "Pharmacy law", None, "medium", "In Ghana, licensed chemical sellers may sell:", ["All prescription-only medicines", "Only approved over-the-counter medicines", "Controlled drugs", "Injectable antibiotics"], 1, "Licensed chemical sellers are restricted to the approved OTC medicines list.", [LAWREF])
M(GPPQE, "Professional ethics", None, "easy", "Respecting a patient's right to refuse treatment reflects which principle?", ["Beneficence", "Autonomy", "Justice", "Non-maleficence"], 1, "Autonomy is respect for self-determination.")
M(GPPQE, "Professional ethics", None, "medium", "A pharmacist may disclose confidential patient information without consent:", ["To a curious neighbour", "When required by law or to prevent serious harm", "To a drug representative", "Never under any circumstance"], 1, "Legal obligation or serious risk may justify disclosure; otherwise confidentiality applies.")
M(GPPQE, "Professional ethics", None, "medium", "A pharmacist is asked to dispense an obvious prescription forgery. The correct action is:", ["Dispense to avoid conflict", "Decline, retain the prescription where lawful, and report", "Dispense half", "Alter it"], 1, "Public safety and professional integrity require refusal and appropriate reporting.")
M(GPPQE, "Public health", None, "easy", "Which vaccine is given at birth in Ghana's EPI?", ["BCG", "Measles-rubella", "Yellow fever", "Rotavirus"], 0, "BCG (with OPV0) is given at birth.")
M(GPPQE, "Public health", None, "medium", "Which level of prevention is screening for hypertension?", ["Primordial", "Primary", "Secondary", "Tertiary"], 2, "Screening for early detection is secondary prevention.")
M(GPPQE, "Public health", None, "medium", "Insecticide-treated nets are an example of:", ["Curative service", "Vector control", "Chemoprophylaxis", "Immunisation"], 1, "ITNs reduce human-vector contact.")
M(GPPQE, "Clinical pharmacy", None, "medium", "A 'triple whammy' causing AKI consists of:", ["ACEi/ARB + diuretic + NSAID", "Statin + fibrate + niacin", "PPI + clopidogrel + aspirin", "Beta-blocker + CCB + nitrate"], 0, "Combined renal vasodilation loss and volume depletion.")
M(GPPQE, "Clinical pharmacy", None, "medium", "Which parameter best guides gentamicin dose adjustments?", ["Peak and trough levels with renal function", "Blood glucose", "INR", "Serum calcium"], 0, "Narrow therapeutic index; adjust to renal function and levels.")
M(GPPQE, "Pharmacology", None, "medium", "Which enzyme is inhibited by statins?", ["ACE", "HMG-CoA reductase", "Cyclo-oxygenase", "Xanthine oxidase"], 1, "HMG-CoA reductase is rate-limiting for cholesterol synthesis.")
M(GPPQE, "Pharmacology", None, "hard", "First-pass metabolism is LEAST relevant for which route?", ["Oral", "Intravenous", "Rectal (upper)", "Sublingual swallowed"], 1, "IV delivers drug directly to systemic circulation.")
M(GPPQE, "Pharmacology", None, "medium", "A drug with zero-order elimination at therapeutic doses is:", ["Phenytoin", "Amoxicillin", "Lisinopril", "Paracetamol (usual dose)"], 0, "Phenytoin saturates metabolism (Michaelis-Menten kinetics).")
M(GPPQE, "Pharmaceutical practice", None, "medium", "Which storage condition applies to unopened insulin?", ["Freeze", "Refrigerate at 2-8°C", "Store at 40°C", "Store in direct sunlight"], 1, "Unopened insulin is stored in a fridge; in-use vials/pens per product labelling.")
M(GPPQE, "Pharmaceutical practice", None, "medium", "The 'cold chain' for vaccines requires storage at:", ["−20°C for all vaccines", "+2 to +8°C", "+15 to +25°C", "+30°C"], 1, "Most routine vaccines are stored at +2 to +8°C; some at −15 to −25°C.")
M(GPPQE, "Pharmaceutical practice", None, "medium", "A good dispensing label MUST include:", ["Patient name, drug, strength, dose and directions", "Pharmacist's phone only", "Price only", "Brand slogan"], 0, "Essential label elements ensure safe use.")
# ---- generated calculation questions (answers computed by the calculators; independent checks in tests)
def _opts(correct, fmt, deltas=(0.5, 1.5, 2.0)):
    vals = [correct] + [round(correct * d, 2) for d in deltas]
    import random
    rnd = random.Random(hash(fmt) & 0xffff)
    rnd.shuffle(vals)
    return [fmt.format(v) for v in vals], vals.index(correct)

v = C.iv_rate(1000, 8)["result"]["rate_ml_per_h"]
o, a = _opts(v, "{:g} mL/h"); M(GPPQE, "Pharmaceutical calculations", None, "easy", "Infuse 1000 mL over 8 hours. What is the rate?", o, a, "1000 ÷ 8 = 125 mL/h.")
v = C.drops_per_minute(500, 4, 20)["result"]["drops_per_min"]
o, a = _opts(v, "{:g} drops/min"); M(GPPQE, "Pharmaceutical calculations", None, "medium", "500 mL over 4 hours with a 20 drops/mL set: drops per minute?", o, a, "500 × 20 ÷ 240 = 41.7 drops/min.")
v = C.paediatric_dose(14, 15, 4)["result"]["dose_mg"]
o, a = _opts(v, "{:g} mg"); M(GPPQE, "Pharmaceutical calculations", None, "easy", "Paracetamol 15 mg/kg/dose for a 14-kg child: dose?", o, a, "15 × 14 = 210 mg.")
v = C.dilution(10, v1=None, c2=2, v2=100)["result"]["v1"]
o, a = _opts(v, "{:g} mL"); M(GPPQE, "Pharmaceutical calculations", None, "medium", "How many mL of a 10% stock are needed to make 100 mL of 2% solution?", o, a, "C1V1 = C2V2 → V1 = 2×100÷10 = 20 mL.")
v = C.percentage_strength("w/v", percent=0.9, total=500)["result"]["solute"]
o, a = _opts(v, "{:g} g"); M(GPPQE, "Pharmaceutical calculations", None, "easy", "How many grams of sodium chloride are in 500 mL of 0.9% w/v solution?", o, a, "0.9 g/100 mL × 500 = 4.5 g.")
v = C.alligation(20, 5, 10)["result"]
M(GPPQE, "Pharmaceutical calculations", None, "hard", "In what ratio (20% : 5%) must two strengths be mixed to obtain 10%?", ["1:2", "1:3", "2:1", "1:1"], 0, f"Alligation: parts of 20% = 10−5 = {v['parts_high']:g}; parts of 5% = 20−10 = {v['parts_low']:g} → 1:2.")
v = C.ckd_epi_2021(50, "female", 1.0, "mg/dL")["result"]["egfr_ml_min_1_73m2"]
o, a = _opts(v, "{:g}", (0.6, 1.4, 1.8)); M(GPPQE, "Pharmaceutical calculations", None, "hard", "CKD-EPI 2021 eGFR (mL/min/1.73 m²) for a 50-year-old woman with creatinine 1.0 mg/dL:", o, a, "Computed with the CKD-EPI 2021 equation (κ 0.7, α −0.241, female factor 1.012).")
v = C.bmi(80, 175)["result"]["bmi"]
o, a = _opts(v, "{:g} kg/m²"); M(GPPQE, "Pharmaceutical calculations", None, "easy", "BMI of an adult weighing 80 kg and 175 cm tall:", o, a, "80 ÷ 1.75² = 26.1 kg/m².")

# ---------------------------------------------------------------- structured / case questions
Q.append(dict(exam=PASCO, qtype="structured", stem="A 34-year-old woman (fictional) at 37 weeks has BP 170/112 mmHg, 3+ proteinuria and severe headache. (a) State the diagnosis. (b) Outline the drug management. (c) State the monitoring while on magnesium sulphate.",
  options=[], correct=[], explanation="", model_answer="Severe pre-eclampsia. Magnesium sulphate (loading + maintenance), antihypertensive (nifedipine/labetalol/hydralazine) to <160/110, plan delivery. Monitor reflexes, respiratory rate (≥16), urine output (≥30 mL/h), BP, fetal heart rate; calcium gluconate available.",
  marking_points=["Severe pre-eclampsia", "Magnesium sulphate loading and maintenance dose", "Antihypertensive named (nifedipine, labetalol or hydralazine)", "Target BP below 160/110", "Plan delivery after stabilisation", "Monitor patellar reflexes", "Monitor respiratory rate and urine output", "Calcium gluconate as antidote"],
  category="Hypertensive disorders of pregnancy", rotation_slug=OB, difficulty="medium", references=["WHO 2011 pre-eclampsia recommendations"]))
Q.append(dict(exam=PASCO, qtype="case", stem="Mr K (fictional), 62, on warfarin for AF (INR stable 2-3) is prescribed metronidazole for a dental abscess. Discuss the pharmaceutical care issues.",
  options=[], correct=[], explanation="", model_answer="Metronidazole inhibits warfarin (CYP2C9) metabolism, raising INR and bleeding risk. Consider alternative antibiotic; if used, reduce warfarin dose empirically and check INR within 3 days; counsel on bleeding signs; recheck INR after course ends; avoid alcohol with metronidazole.",
  marking_points=["Identifies CYP2C9 inhibition raising INR", "Bleeding risk", "Suggests alternative or dose reduction", "INR check within 3-5 days", "Counsel on bleeding signs", "Recheck INR after stopping", "Alcohol avoidance with metronidazole"],
  category="Ambulatory care", rotation_slug=AC, difficulty="hard", references=["BNF Appendix 1"]))
Q.append(dict(exam=GPPQE, qtype="structured", stem="List FIVE counselling points for a patient starting warfarin.", options=[], correct=[], explanation="",
  model_answer="Same time each evening; never double a missed dose; consistent vitamin K intake; avoid NSAIDs/aspirin/herbals without advice; report bleeding or black stools; INR monitoring and alert card; avoid alcohol excess.",
  marking_points=["Same time daily", "Missed dose rule", "Consistent diet", "Avoid interacting OTC/herbal medicines", "Bleeding signs", "INR monitoring and alert card"],
  category="Clinical pharmacy", rotation_slug=None, difficulty="medium", references=["BSH warfarin guideline"]))
