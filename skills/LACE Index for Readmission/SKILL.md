---
name: LACE Index for Readmission
description: Predicts 30-day readmission or death risk in patients on medicine and surgery wards using Length of stay, Acuity, Comorbidities (Charlson), and ED visits.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: lace_score
    type: integer
    description: Total LACE score (0-19)
  - name: length_of_stay_points
    type: integer
    description: Points for length of stay component
  - name: acuity_points
    type: integer
    description: Points for acute/emergent admission
  - name: charlson_points
    type: integer
    description: Points for Charlson Comorbidity Index
  - name: ed_visits_points
    type: integer
    description: Points for ED visits in past 6 months
  - name: risk_category
    type: string
    description: Risk category (low, moderate, high)
---

# LACE Index for Readmission

## Description
The LACE Index predicts the risk of 30-day readmission or death in patients discharged from medicine and surgery wards. It combines four components: Length of stay, Acuity of admission, Comorbidities (Charlson Comorbidity Index), and Emergency Department visits.

## Clinical Use Case
Use this calculator to identify patients at high risk for hospital readmission within 30 days of discharge, enabling targeted discharge planning and follow-up interventions.

## Calculation Steps

### L - Length of Stay (days)
- 1 day → 1 point
- 2 days → 2 points
- 3 days → 3 points
- 4-6 days → 4 points
- 7-13 days → 5 points
- ≥14 days → 7 points

### A - Acute (Emergent) Admission
- No → 0 points
- Yes → 3 points

### C - Charlson Comorbidity Index
- 0 points → 0
- 1 point → 1
- 2 points → 2
- 3 points → 3
- ≥4 points → 5

The Charlson Comorbidity Index (without age) includes:
- 1 point each: MI, CHF, PVD, CVD, Dementia, COPD, Connective tissue disease, Ulcer disease, Mild liver disease, Diabetes without complications
- 2 points each: Hemiplegia, Moderate/severe renal disease, Diabetes with end-organ damage, Solid tumor without metastasis, Leukemia, Lymphoma
- 3 points: Moderate/severe liver disease
- 6 points each: Metastatic solid tumor, AIDS

### E - ED Visits within 6 months (excluding current admission's ED visit)
- 0 visits → 0 points
- 1 visit → 1 point
- 2 visits → 2 points
- 3 visits → 3 points
- ≥4 visits → 4 points

## Interpretation
- Score 0-4: Low risk of 30-day readmission
- Score 5-9: Moderate risk
- Score ≥10: High risk (≈20%+ readmission rate)

## How to Run
bash
python "LACE Index for Readmission/scripts/main.py" --patient_id <PATIENT_ID>



## References
- van Walraven C, et al. Derivation and validation of an index to predict early death or unplanned readmission after discharge from hospital to the community. CMAJ. 2010;182(6):551-557.
- MDCalc: https://www.mdcalc.com/calc/3805/lace-index-readmission
