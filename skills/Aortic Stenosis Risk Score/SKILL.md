---
name: Aortic Stenosis Risk Score
description: Estimate risk of cardiovascular events in patients with aortic stenosis based on age, sex, peak jet velocity, hs-cTnI, and ECG LVH with strain.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: risk_score
    type: integer
    description: Total risk score (0-5), higher scores indicate greater risk of adverse cardiovascular events
---

# Aortic Stenosis Risk Score

## Description
The Aortic Stenosis Risk Score is a validated clinical prediction tool that estimates the risk of cardiovascular events in patients with aortic stenosis. It was developed to identify patients with mid-wall myocardial fibrosis—a marker of early ventricular decompensation—and to provide incremental prognostic value over conventional markers.

## Clinical Use Case
Use this score in patients with known aortic stenosis to:
- Estimate the likelihood of adverse cardiovascular events
- Identify patients who may benefit from expedited surgical or transcatheter intervention
- Complement conventional assessments of AS severity (gradients, valve area) especially in low-flow/low-gradient states

## Calculation Steps
The score assigns 1 point for each of the following five criteria:

| Criterion | Threshold | Points |
|---|---|---|
| Age | >65 years | 1 |
| Sex | Male | 1 |
| Peak aortic jet velocity | >4.0 m/s | 1 |
| High-sensitivity cardiac troponin I | >16 ng/L | 1 |
| ECG LVH with strain pattern | Present | 1 |

**Total Score = sum of points (range 0–5)**

## Interpretation

| Score | Risk Category | Interpretation |
|---|---|---|
| 0–1 | Low risk | Low likelihood of myocardial fibrosis; favorable prognosis |
| 2–3 | Intermediate risk | Moderate likelihood of fibrosis; closer surveillance warranted |
| 4–5 | High risk | High likelihood of myocardial fibrosis; significantly elevated risk of adverse cardiovascular events; expedited intervention should be considered |

## Data Sources (EHR)
- **Age/sex**: `patient_information` table and `examination_report` table
- **Peak aortic jet velocity**: `examination_report` table (echocardiography reports)
- **hs-cTnI**: `laboratory_result` table (cardiac biomarkers)
- **ECG LVH with strain**: `examination_report` table (ECG reports)

## How to Run
bash
python "Aortic Stenosis Risk Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
Chin CWL, Messika-Zeitoun D, Shah ASV, et al. A Clinical Risk Score of Myocardial Fibrosis Predicts Adverse Outcomes in Aortic Stenosis. Eur Heart J. 2015;36(28):1833-1840.