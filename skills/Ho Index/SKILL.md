---
name: Ho Index
description: Predicts outcome of medical therapy (IV steroids) in acute severe ulcerative colitis on day 3 of admission
inputs:
  - name: stool_frequency
    type: float
    description: Mean stool frequency over 24 hours (stools/day) on day 3
  - name: colonic_dilatation
    type: boolean
    description: Presence of colonic dilatation on abdominal imaging
  - name: albumin
    type: float
    description: Serum albumin level in g/dL
outputs:
  - name: ho_index_score
    type: integer
    description: Total Ho Index score (0-9)
  - name: risk_category
    type: string
    description: Risk of medical therapy failure (Low/Intermediate/High)
---

# Ho Index

## Description
The Ho Index predicts the likelihood of medical therapy failure (IV steroids) in patients with acute severe ulcerative colitis (ASUC) on day 3 of admission. It integrates clinical, radiographic, and laboratory parameters to stratify patients into low, intermediate, or high risk categories for failing medical therapy.

## Clinical Use Case
Use this calculator on day 3 of admission for acute severe ulcerative colitis to determine whether the patient is likely to respond to IV steroids alone, or whether early escalation to rescue therapy (infliximab, cyclosporine) or surgical consultation should be considered.

## Calculation Steps
1. **Mean stool frequency (stools/24 hrs):**
   - ≤4: 0 points
   - >4 to ≤6: +1 point
   - >6 to ≤9: +2 points
   - >9: +4 points
2. **Colonic dilatation on imaging:**
   - Absent: 0 points
   - Present: +4 points
3. **Hypoalbuminemia (Albumin ≤3 g/dL):**
   - No: 0 points
   - Yes: +1 point
4. **Total score** = sum of all components
5. **Risk interpretation:**
   - Score 0-1: Low risk of medical therapy failure (~11%)
   - Score 2-3: Intermediate risk
   - Score ≥4: High risk of medical therapy failure — consider rescue therapy or surgery

## Interpretation
- **Low risk (0-1):** IV steroids alone likely sufficient; continue current regimen with monitoring.
- **Intermediate risk (2-3):** May respond to IV steroids but requires close monitoring; consider early discussion of rescue options.
- **High risk (≥4):** Significant likelihood of steroid failure; consider early escalation to infliximab, cyclosporine, or surgical consultation.

## References
- Ho GT, et al. Predicting the outcome of severe ulcerative colitis: development and validation of a clinical prediction model. Gut. 2015;64(8):1222-1229.
- MDCalc: https://www.mdcalc.com/calc/10511/ho-index

## How to Run
bash
python "Ho Index/scripts/main.py" --patient_id <PATIENT_ID>

The script will automatically query the EHR database for stool frequency (day 3 vital signs), colonic dilatation status (abdominal imaging reports), and albumin level (laboratory results), then compute and display the Ho Index score and risk category.