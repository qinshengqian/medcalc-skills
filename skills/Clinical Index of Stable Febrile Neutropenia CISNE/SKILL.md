---
name: Clinical Index of Stable Febrile Neutropenia (CISNE)
description: Identifies febrile neutropenia patients with solid tumors at low risk of serious complications, helping determine suitability for outpatient management.
inputs:
  - name: ecog_ps
    type: integer
    description: ECOG Performance Status score (0-5). PS <2 scores 0 points; PS >=2 scores +2 points.
  - name: glucose_mg_dl
    type: float
    description: Initial blood glucose in mg/dL. >=121 mg/dL (or >=250 in diabetics/steroids) scores +2 points.
  - name: copd
    type: boolean
    description: COPD diagnosis on therapy (steroids, supplemental O2, or bronchodilators). If present, scores +1 point.
  - name: cv_disease
    type: boolean
    description: Chronic heart conditions (e.g., cor pulmonale, heart failure, cardiomyopathy, hypertensive heart disease, arrhythmias, valvular disease). If present, scores +1 point.
  - name: mucositis_grade
    type: integer
    description: NCI mucositis grade. Grade >=2 (painful erythema, edema, or ulcers but can eat/swallow) scores +1 point.
  - name: monocytes_abs
    type: float
    description: Absolute monocyte count in cells/µL. <200 cells/µL scores +1 point; >=200 scores 0 points.
outputs:
  - name: cisne_score
    type: integer
    description: Total CISNE score (0-8). Higher scores indicate higher risk of complications.
  - name: risk_category
    type: string
    description: Risk classification based on CISNE score. Score 0 = Low risk (Category I, 1.1% complication risk); Score >0 = Higher risk.
---

# Clinical Index of Stable Febrile Neutropenia (CISNE)

## Description
The Clinical Index of Stable Febrile Neutropenia (CISNE) is a validated clinical prediction tool designed to identify febrile neutropenia patients with solid tumors who are at low risk of serious complications and may be candidates for outpatient management with oral antibiotics and close follow-up.

## Clinical Use Case
Use in adult outpatients (≥18 years old) with:
- Solid tumor (not hematologic malignancy)
- Fever ≥38°C (100.4°F) over 1 hour
- Neutropenia (ANC ≤500 cells/mm³, or ANC ≤1000 with expected decrease to ≤500)
- Clinically stable (no acute organ failure, severe infection, hypotension, or other reason for admission)

**Do NOT use** in patients with acute organ failure, severe infection, hypotension, or other reasons requiring hospitalization.

## Calculation Steps
1. **ECOG Performance Status**: Assign +2 points if ECOG PS ≥2; otherwise 0 points.
2. **Stress-induced hyperglycemia**: Assign +2 points if initial blood glucose ≥121 mg/dL (or ≥250 mg/dL in diabetics or patients on steroids); otherwise 0 points.
3. **COPD**: Assign +1 point if COPD diagnosis on therapy with steroids, supplemental O₂, or bronchodilators; otherwise 0 points.
4. **Cardiovascular disease history**: Assign +1 point if chronic heart condition present (excluding single uncomplicated episode of AFib); otherwise 0 points.
5. **NCI mucositis grade ≥2**: Assign +1 point if painful erythema, edema, or ulcers present but eating/swallowing still possible; otherwise 0 points.
6. **Monocytes**: Assign +1 point if absolute monocyte count <200 cells/µL; otherwise 0 points.
7. Sum all points for total CISNE score.

## Interpretation
| CISNE Score | Risk Category | Complication Risk (7 days) | Management |
|-------------|---------------|---------------------------|-------------|
| 0 | Low risk (Category I) | ~1.1% | Consider discharge with oral antibiotics after discussion with oncology |
| 1–2 | Intermediate risk (Category II) | ~9.4% | Inpatient admission with IV antibiotics; not safe for outpatient management |
| ≥3 | High risk (Category III) | ~46.6% | Inpatient admission with IV antibiotics and close monitoring; high risk of serious complications |

## How to Run
Run the script with the patient_id argument:
bash
python "Clinical Index of Stable Febrile Neutropenia CISNE/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "Clinical Index of Stable Febrile Neutropenia CISNE/scripts/main.py" --patient_id P000651_6e0df70a


## References
- Carmona-Bayonas A, et al. Validation of the Clinical Index of Stable Febrile Neutropenia. J Clin Oncol. 2015;33(32):3822-3829.
- MDCalc: Clinical Index of Stable Febrile Neutropenia (CISNE). https://www.mdcalc.com/calc/3997/clinical-index-stable-febrile-neutropenia-cisne
