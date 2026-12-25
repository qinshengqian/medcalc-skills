---
name: PSI/PORT Score: Pneumonia Severity Index for CAP
description: Estimates mortality risk and recommends disposition for adult patients with community-acquired pneumonia using the Pneumonia Severity Index (PSI/PORT score).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: total_score
    type: integer
    description: The total PSI/PORT score in points
  - name: risk_class
    type: string
    description: The risk class (I, II, III, IV, or V) based on the total score
  - name: predicted_mortality
    type: string
    description: The predicted 30-day mortality range associated with the risk class
  - name: disposition
    type: string
    description: Recommended care disposition (outpatient, observation, inpatient)
---

# PSI/PORT Score: Pneumonia Severity Index for CAP

## Description
The PSI/PORT Score (Pneumonia Severity Index, also known as the PORT Score) is a clinical prediction rule that estimates 30-day mortality for adult patients with community-acquired pneumonia (CAP). It uses 20 variables spanning demographics, comorbidities, physical examination findings, and laboratory/radiographic results to stratify patients into risk classes that guide treatment disposition decisions.

## Clinical Use Case
This calculator is used when an adult patient presents with community-acquired pneumonia to:
- Determine the severity of illness and risk of mortality
- Guide disposition decisions (outpatient vs. inpatient vs. ICU)
- Identify patients who require aggressive intervention and monitoring
- Provide objective prognostic data for family discussions

## Calculation Steps

### Step 1: Determine Risk Class Eligibility
- If patient is ≤50 years old AND has none of the following: neoplastic disease, CHF, cerebrovascular disease, renal disease, liver disease, altered mental status, pulse ≥125, RR ≥30, SBP ≤90, temperature <35°C or ≥40°C → assign **Risk Class I** (no further scoring needed)
- Otherwise, proceed to Step 2

### Step 2: Calculate Point Total

| Variable | Points |
|---|---|
| Age (years) | +Age (in years) |
| Female sex | -10 |
| Male sex | 0 |
| Nursing home resident | +10 |
| Neoplastic disease | +30 |
| Liver disease | +20 |
| Congestive heart failure | +10 |
| Cerebrovascular disease | +10 |
| Renal disease | +10 |
| Altered mental status | +20 |
| Respiratory rate ≥30/min | +20 |
| Systolic BP <90 mmHg | +20 |
| Temperature <35°C or ≥39.9°C | +15 |
| Pulse ≥125/min | +10 |
| pH <7.35 | +30 |
| BUN ≥30 mg/dL (≥11 mmol/L) | +20 |
| Sodium <130 mmol/L | +20 |
| Glucose ≥250 mg/dL (≥14 mmol/L) | +10 |
| Hematocrit <30% | +10 |
| PaO2 <60 mmHg (<8 kPa) | +10 |
| Pleural effusion on X-ray | +10 |

### Step 3: Determine Risk Class

| Score | Risk Class | Mortality | Disposition |
|---|---|---|---|
| ≤70 | II | 0.6% | Outpatient care |
| 71-90 | III | 0.9% | Outpatient vs. Observation admission |
| 91-130 | IV | 9.3% | Inpatient admission |
| >130 | V | 27.0% | Inpatient admission (consider ICU) |

**Note:** Risk Class I is assigned in Step 1 when criteria are met (mortality ~0.1%, outpatient care).

## Interpretation
- **Class I (≤50, no comorbidities/abnormalities):** Very low risk; outpatient management appropriate
- **Class II (≤70 points):** Low risk; outpatient care suitable
- **Class III (71-90 points):** Low-moderate risk; observation or brief inpatient stay may be appropriate
- **Class IV (91-130 points):** Moderate risk; inpatient admission warranted
- **Class V (>130 points):** High risk; inpatient admission with consideration for ICU-level care

## How to Run
bash
python PSI-PORT\ Score/scripts/main.py --patient_id <PATIENT_ID>


## References
- Fine MJ, Auble TE, Yealy DM, et al. A prediction rule to identify low-risk patients with community-acquired pneumonia. N Engl J Med. 1997;336(4):243-250.
- MDCalc PSI/PORT Score: https://www.mdcalc.com/calc/33/psi-port-score-pneumonia-severity-index-cap