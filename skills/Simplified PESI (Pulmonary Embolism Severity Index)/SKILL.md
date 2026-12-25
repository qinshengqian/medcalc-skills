---
name: Simplified PESI (Pulmonary Embolism Severity Index)
description: Stratifies short-term outcome risk in patients with confirmed pulmonary embolism to guide disposition (outpatient vs. inpatient management).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: sPESI_score
    type: integer
    description: Total Simplified PESI score (0-6)
  - name: risk_class
    type: string
    description: Risk classification (low risk = 0, high risk >= 1)
---

# Simplified PESI (Pulmonary Embolism Severity Index)

## Description
The Simplified PESI (sPESI) is a validated risk stratification tool for patients with confirmed acute pulmonary embolism (PE). It predicts 30-day mortality and helps determine whether a patient is safe for outpatient management or requires hospital admission.

## Clinical Use Case
Use this calculator for patients with confirmed PE (by CTPA, V/Q scan, or angiography) to assess short-term outcome risk and guide disposition decisions.

## Calculation Steps
The sPESI assigns 1 point for each of the following criteria that are present:

| Criterion | Points |
|---|---|
| Age > 80 years | 1 |
| History of cancer (active or treated within 6 months) | 1 |
| Chronic cardiopulmonary disease (heart failure or active lung disease) | 1 |
| Heart rate ≥ 110 bpm | 1 |
| Systolic blood pressure < 100 mmHg | 1 |
| Oxygen saturation < 90% (with or without supplemental oxygen) | 1 |

**Total Score** = Sum of all criteria present (range: 0–6)

## Interpretation
- **Score = 0 (Low Risk)**: 30-day mortality ~1.1%. Patient may be considered for outpatient management if adequate support and follow-up are available.
- **Score ≥ 1 (High Risk)**: 30-day mortality ~8.9%. Hospital admission is recommended for further monitoring and treatment.

## How to Run
bash
python "Simplified PESI (Pulmonary Embolism Severity Index)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Jiménez D, et al. Simplification of the Pulmonary Embolism Severity Index for Prognostication in Patients With Acute Symptomatic Pulmonary Embolism. Arch Intern Med. 2010;170(15):1383-1389.
- Aujesky D, et al. Outpatient Versus Inpatient Treatment for Patients With Acute Pulmonary Embolism: An International, Open-Label, Randomised, Non-Inferiority Trial. Lancet. 2011;378(9785):41-48.