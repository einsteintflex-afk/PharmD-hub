"""The 28-part standard clinical learning format. Order matters."""
SECTIONS = [
    ("definition", "Definition"), ("classification", "Classification"), ("epidemiology", "Epidemiology"),
    ("aetiology", "Aetiology"), ("risk_factors", "Risk factors"), ("pathophysiology", "Pathophysiology"),
    ("clinical_presentation", "Clinical presentation"), ("diagnosis", "Diagnosis"),
    ("differential_diagnosis", "Differential diagnosis"), ("investigations", "Investigations"),
    ("lab_interpretation", "Interpretation of laboratory results"), ("treatment_objectives", "Treatment objectives"),
    ("non_pharmacological", "Non-pharmacological management"), ("pharmacological", "Pharmacological management"),
    ("mechanisms", "Drug mechanisms of action"), ("dosages", "Dosages and administration"),
    ("dose_adjustments", "Dose adjustments"), ("contraindications", "Contraindications"),
    ("adverse_reactions", "Adverse drug reactions"), ("interactions", "Drug interactions"),
    ("monitoring", "Monitoring"), ("special_populations", "Special populations"),
    ("pharmaceutical_care", "Pharmaceutical care"), ("counselling", "Patient counselling"),
    ("clinical_cases", "Clinical cases (fictional)"), ("clinical_pearls", "Clinical pearls"),
    ("examination_questions", "Examination questions"), ("references", "References"),
]
SECTION_KEYS = [k for k, _ in SECTIONS]
