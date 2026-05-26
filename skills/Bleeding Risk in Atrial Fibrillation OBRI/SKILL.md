---
name: Bleeding Risk in Atrial Fibrillation: OBRI
description: The Outpatient Bleeding Risk Index (OBRI) estimates risk of major bleeding in atrial fibrillation patients while on oral anticoagulation.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: history_of_stroke
    type: boolean
    description: Whether the patient has a history of prior stroke or TIA
  - name: history_of_gi_bleeding
    type: boolean
    description: Whether the patient has a history of gastrointestinal bleeding
  - name: serious_comorbidity
    type: boolean
    description: Whether the patient has serious comorbidities (e.g., CKD, liver disease, heart failure, diabetes, hypertension with end-organ damage)
outputs:
  - name: obri_score
    type: integer
    description: Total OBRI score (0-4)
  - name: risk_category
    type: string
    description: Bleeding risk category (Low, Intermediate, High)
---

# Bleeding Risk in Atrial Fibrillation: OBRI

## Description
The Outpatient Bleeding Risk Index (OBRI) estimates the risk of major bleeding in patients with atrial fibrillation who are on oral anticoagulation therapy. It is a simple 4-variable clinical tool that can be applied at the bedside to help guide anticoagulation decisions.

## Clinical Use Case
This calculator is used when evaluating bleeding risk in patients with atrial fibrillation who are being considered for or are currently on oral anticoagulation. It helps clinicians weigh the benefits of stroke prevention against the risk of major bleeding complications.

## Calculation Steps
The OBRI score is calculated by summing points across 4 variables:

| Variable | Criteria | Points |
|---|---|---|
| Age | ≥ 65 years | 1 |
| History of Stroke | Prior stroke or TIA | 1 |
| History of GI Bleeding | Prior gastrointestinal bleeding | 1 |
| Serious Comorbidity | Recent MI, hematocrit <30%, diabetes, creatinine >1.5, or other serious condition | 1 |

**Total Score Range:** 0-4

## Interpretation

| Score | Risk Category | Major Bleeding Rate (approximate) |
|---|---|---|
| 0 | Low | ~2-3% per year |
| 1-2 | Intermediate | ~5-8% per year |
| 3-4 | High | ~10-12%+ per year |

A high OBRI score does not automatically contraindicate anticoagulation; rather, it should prompt closer monitoring, correction of modifiable risk factors, and shared decision-making with the patient.

## References
- Aspinall SL, DeSanzo BE, Trilli LE, et al. Bleeding Risk Index in an anticoagulation clinic. Assessment by indication and implications for care. Journal of General Internal Medicine 2005, 20 (11): 1008-13.

## How to Run
bash
python "Bleeding Risk in Atrial Fibrillation OBRI/scripts/main.py" --patient_id <PATIENT_ID>
