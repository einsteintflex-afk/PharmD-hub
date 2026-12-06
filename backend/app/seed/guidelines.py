"""Guideline library metadata: links to the publishing organisation only; no copyrighted text is reproduced.
Dates/versions are the ones published by the organisations; confirm and update via the admin screen."""
G = lambda t, org, cat, pub, ver, url, summ: dict(title=t, organisation=org, category=cat, published_on=pub, version_info=ver, source_url=url, summary=summ,
                                                  licence_note="Link only: document not reproduced. Follow the publisher's licence terms.")
GUIDELINES = [
 G("Standard Treatment Guidelines (Ghana)", "Ghana Ministry of Health", "National guidelines", None, "Check the Ministry's current edition (7th edition published 2017)", "https://www.moh.gov.gh/", "National standard treatment guidelines and essential medicines list. Administrators can upload a licensed copy."),
 G("Ghana Health Service clinical protocols and policies", "Ghana Health Service", "National guidelines", None, "Various", "https://ghs.gov.gh/", "Public-health and clinical programme protocols (EPI, malaria, TB, HIV, maternal and child health)."),
 G("Guidelines for malaria", "WHO", "Infectious diseases", None, "Living guideline: check the current version", "https://www.who.int/teams/global-malaria-programme/guidelines-for-malaria", "WHO living guideline on prevention, diagnosis and treatment of malaria."),
 G("Consolidated guidelines on HIV prevention, testing, treatment, service delivery and monitoring", "WHO", "Infectious diseases", "2021", "2021 edition (with later updates)", "https://www.who.int/publications/i/item/9789240031593", "WHO recommendations on antiretroviral therapy and HIV service delivery."),
 G("WHO recommendations for the prevention and treatment of postpartum haemorrhage", "WHO", "Obstetrics", "2012", "2012 (updated 2017 and 2025 reviews)", "https://www.who.int/publications/i/item/9789241548502", "Recommendations on uterotonics and PPH management."),
 G("WHO recommendations for prevention and treatment of pre-eclampsia and eclampsia", "WHO", "Obstetrics", "2011", "2011", "https://www.who.int/publications/i/item/9789241548335", "Magnesium sulphate, antihypertensives, timing of delivery."),
 G("Pocket book of hospital care for children", "WHO", "Paediatrics", "2013", "2nd edition (2013)", "https://www.who.int/publications/i/item/978-92-4-154837-3", "Hospital-based paediatric guidelines including diarrhoea, pneumonia, malnutrition."),
 G("WHO Model List of Essential Medicines", "WHO", "Essential medicines", None, "Updated every two years", "https://www.who.int/groups/expert-committee-on-selection-and-use-of-essential-medicines/essential-medicines-lists", "Reference list of priority medicines for a health system."),
 G("Global guidelines for the prevention of surgical site infection", "WHO", "Surgery", "2018", "2nd edition (2018)", "https://www.who.int/publications/i/item/9789241550475", "Evidence-based recommendations to prevent SSI."),
 G("mhGAP Intervention Guide", "WHO", "Mental health", "2016", "Version 2.0 (2016)", "https://www.who.int/publications/i/item/9789241549790", "Mental, neurological and substance-use disorders in non-specialist settings."),
 G("Hypertension in adults: diagnosis and management (NG136)", "NICE", "Cardiovascular", "2019", "NG136 (with updates)", "https://www.nice.org.uk/guidance/ng136", "Diagnosis, monitoring and drug treatment of adult hypertension."),
 G("Depression in adults: treatment and management (NG222)", "NICE", "Mental health", "2022", "NG222", "https://www.nice.org.uk/guidance/ng222", "Treatment pathways for depression in adults."),
 G("Hypertension in pregnancy: diagnosis and management (NG133)", "NICE", "Obstetrics", "2019", "NG133", "https://www.nice.org.uk/guidance/ng133", "Management of hypertensive disorders of pregnancy."),
 G("British National Formulary (BNF)", "BNF / NICE", "Drug reference", None, "Continuously updated", "https://bnf.nice.org.uk/", "Reference for medicines information, dosing and interactions (licence terms apply)."),
 G("KDIGO Clinical Practice Guideline for the Evaluation and Management of CKD", "KDIGO", "Nephrology", "2024", "2024", "https://kdigo.org/guidelines/ckd-evaluation-and-management/", "Staging, risk prediction and management of chronic kidney disease."),
 G("KDIGO Clinical Practice Guideline for Diabetes Management in CKD", "KDIGO", "Nephrology", "2022", "2022", "https://kdigo.org/guidelines/diabetes-in-ckd/", "Glycaemic and cardiorenal management in diabetic kidney disease."),
 G("Standards of Care in Diabetes", "ADA", "Endocrinology", None, "Updated annually (use the current year)", "https://professional.diabetes.org/standards-of-care", "Annual standards covering diagnosis, glycaemic targets, pharmacotherapy and complications."),
 G("Infectious Diseases Society of America practice guidelines", "IDSA", "Infectious diseases", None, "Guideline-specific", "https://www.idsociety.org/practice-guideline/practice-guidelines/", "Collection of IDSA clinical practice guidelines (pneumonia, UTI, sepsis, etc.)."),
 G("ACOG Clinical Practice Guidelines and Practice Bulletins", "ACOG", "Obstetrics", None, "Bulletin-specific", "https://www.acog.org/clinical/clinical-guidance", "Obstetrics and gynaecology clinical guidance (e.g. PB 222 on preeclampsia)."),
 G("Global Strategy for Asthma Management and Prevention", "GINA", "Respiratory", None, "Updated annually", "https://ginasthma.org/reports/", "Annual GINA report: asthma diagnosis, treatment tracks and exacerbations."),
 G("Global Strategy for Prevention, Diagnosis and Management of COPD", "GOLD", "Respiratory", None, "Updated annually", "https://goldcopd.org/", "Annual GOLD report on COPD."),
 G("Guidelines for the management of elevated blood pressure and hypertension", "ESC", "Cardiovascular", "2024", "2024 ESC Guidelines", "https://www.escardio.org/Guidelines/Clinical-Practice-Guidelines", "ESC guideline on hypertension."),
 G("Emergency treatment of anaphylactic reactions", "Resuscitation Council UK", "Emergency", None, "Check the current edition", "https://www.resus.org.uk/library/additional-guidance/guidance-anaphylaxis", "Anaphylaxis algorithm and drug doses."),
 G("Surviving Sepsis Campaign guidelines", "SCCM/ESICM", "Emergency", None, "International guidelines (periodically updated)", "https://www.sccm.org/survivingsepsiscampaign/guidelines-and-resources", "Sepsis and septic shock management."),
]
NEWS_SOURCES = [
    ("WHO News", "https://www.who.int/rss-feeds/news-english.xml", "who"),
    ("FDA Press Announcements", "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml", "fda-alerts"),
    ("FDA MedWatch Safety Alerts", "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/medwatch/rss.xml", "fda-alerts"),
]
