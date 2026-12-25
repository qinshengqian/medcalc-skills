---
name: Gestational Age
description: Calculates current gestational age for pregnant patients based on reconciled EDD and visit date, or gestational age at birth for neonates based on birth date and EDD. For pregnant patients, classifies current gestational age and provides term/preterm status. For neonates, classifies prematurity severity, calculates corrected age, and provides clinical guidance on age correction.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to look up visit date, EDD, birth date, and gestational age from clinical records.
outputs:
  - name: gestational_age_weeks
    type: float
    description: Gestational age in weeks (current for pregnant patients, at birth for neonates)
  - name: gestational_age_weeks_and_days
    type: string
    description: Gestational age expressed as weeks and days (e.g., '37 weeks + 0 days')
  - name: gestational_age_classification
    type: string
    description: Classification of gestational age (Preterm, Early term, Full term, Late term, Post term) for pregnant patients, or prematurity classification for neonates
  - name: reconciled_edd
    type: string
    description: The reconciled estimated due date used for calculation
  - name: calculation_date
    type: string
    description: The date on which gestational age was calculated
  - name: days_remaining_to_edd
    type: integer
    description: Number of days remaining until EDD (for pregnant patients)
  - name: ga_source
    type: string
    description: Source of the gestational age calculation (reconciled_edd, diagnostic_record, etc.)
---

# Gestational Age

## Description
This calculator determines the current gestational age for pregnant patients by comparing the visit/admission date to the reconciled estimated due date (EDD). It assumes a standard full-term gestation of 40 weeks (280 days). For neonatal patients, it calculates gestational age at birth and corrected age for prematurity assessment.

## Clinical Use Case
- Determining current gestational age for pregnant patients at the time of clinical encounter
- Assessing whether a pregnant patient has reached term (≥37 weeks) to guide delivery timing decisions
- Interpreting fetal testing thresholds based on gestational age
- Assessing prematurity severity in newborns and children with a history of preterm birth
- Calculating corrected age for growth chart plotting in premature infants

## Calculation Steps

### For Pregnant Patients:
1. Retrieve the most recent visit/admission date from `visit_inpatient` table
2. Retrieve the reconciled EDD from clinical records (admission_record, examination_report) or from prior Pregnancy Due Dates Calculator results
3. Calculate gestational age: `GA_days = 280 - (EDD - visit_date).days`; `GA_weeks = GA_days / 7`
4. Express as weeks + days: `weeks = int(GA_weeks)`, `days = round((GA_weeks % 1) * 7)`
5. Classify gestational age:
   - < 37 weeks: Preterm
   - 37 to < 39 weeks: Early term
   - 39 to < 41 weeks: Full term
   - 41 to < 42 weeks: Late term
   - >= 42 weeks: Post term
6. Calculate days remaining until EDD

### For Neonatal Patients:
1. Retrieve the patient's birth date from `patient_information` table
2. Retrieve EDD from clinical records or gestational age from diagnostic records
3. Calculate GA at birth: `GA_weeks = 40 - (EDD - birth_date) / 7`
4. Classify prematurity severity
5. Calculate corrected age for premature infants
6. Provide age correction guidance

## Interpretation
- **Gestational age < 37 weeks**: Preterm — different fetal testing thresholds apply; delivery may be indicated for maternal/fetal indications but corticosteroids and tocolysis considerations differ
- **Gestational age 37 to < 39 weeks**: Early term — delivery acceptable for maternal/fetal indications; some neonatal risks still elevated compared to full term
- **Gestational age ≥ 39 weeks**: Full term — optimal timing for delivery in absence of complications
- **Corrected age** (neonates): Used for growth assessment in preterm infants; subtract weeks of prematurity from chronological age

## References
- ACOG Committee Opinion No. 700: Methods for Estimating the Due Date. Obstet Gynecol. 2017;129(5):e150-e154.
- American Academy of Pediatrics. Age Terminology During the Perinatal Period. Pediatrics. 2004.
- Engle WA, et al. Age terminology during the perinatal period. Pediatrics. 2004;114(5):1362-1364.

## How to Run
bash
python "Gestational Age/scripts/main.py" --patient_id <PATIENT_ID>
