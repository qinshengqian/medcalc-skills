---
name: CHA₂DS₂-VASc Score for Atrial Fibrillation Stroke Risk
description: Predicts annual stroke risk in nonvalvular atrial fibrillation to guide anticoagulation decisions
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: chads2_vasc_score
    type: integer
    description: Total CHA₂DS₂-VASc score (0-9)
  - name: annual_stroke_risk
    type: float
    description: Estimated annual stroke risk percentage
  - name: recommendation
    type: string
    description: Anticoagulation recommendation based on score and sex
---

# CHA₂DS₂-VASc Score for Atrial Fibrillation Stroke Risk

## Description
The CHA₂DS₂-VASc score is a validated clinical prediction rule for estimating the risk of stroke in patients with nonvalvular atrial fibrillation (AF). It is an extension of the original CHADS₂ score, adding additional stroke risk factors to better identify truly low-risk patients and guide anticoagulation therapy decisions.

## Clinical Use Case
Used in patients with nonvalvular atrial fibrillation to determine whether anticoagulation (warfarin, DOACs) is indicated for stroke prevention. It is recommended by major guidelines including ACC/AHA/HRS and ESC.

## Calculation Steps
The score is calculated by summing the following components:

| Component | Points |
|-----------|--------|
| Congestive Heart Failure / Left Ventricular Dysfunction | 1 |
| Hypertension | 1 |
| Age ≥ 75 years | 2 |
| Diabetes Mellitus | 1 |
| Stroke / TIA / Thromboembolism (prior) | 2 |
| Vascular Disease (prior MI, PAD, or aortic plaque) | 1 |
| Age 65–74 years | 1 |
| Sex Category (Female) | 1 |

**Maximum score: 9** (for females), **8** (for males, since sex category point only applies to females)

## Interpretation

### For Men:
- Score 0: Low risk — No antithrombotic therapy recommended
- Score 1: Moderate risk — Consider anticoagulation (Class IIa recommendation)
- Score ≥2: High risk — Anticoagulation recommended (Class I recommendation)

### For Women:
- Score 0 (or 1 with sex point only): Low risk — No antithrombotic therapy recommended
- Score 2 (or 3 with sex point only): Consider anticoagulation
- Score ≥3 (or ≥2 non-sex points): Anticoagulation recommended

### Annual Stroke Risk by Score (Adjusted for Men):
| Score | Annual Stroke Risk (%) |
|-------|----------------------|
| 0 | 0.0 |
| 1 | 1.3 |
| 2 | 2.2 |
| 3 | 3.2 |
| 4 | 4.0 |
| 5 | 6.7 |
| 6 | 9.8 |
| 7 | 9.6 |
| 8 | 6.7 |
| 9 | 15.2 |

## References
- Lip GYH, et al. Refining clinical risk stratification for predicting stroke and thromboembolism in atrial fibrillation using a novel risk factor-based approach. Chest. 2010;137(2):263-272.
- January CT, et al. 2014 AHA/ACC/HRS Guideline for the Management of Patients With Atrial Fibrillation. JACC. 2014;64(21):e1-e76.
- Kirchhof P, et al. 2016 ESC Guidelines for the management of atrial fibrillation. Eur Heart J. 2016;37(38):2893-2962.

## How to Run
bash
python "CHA₂DS₂-VASc Score for Atrial Fibrillation Stroke Risk/scripts/main.py" --patient_id <PATIENT_ID>
