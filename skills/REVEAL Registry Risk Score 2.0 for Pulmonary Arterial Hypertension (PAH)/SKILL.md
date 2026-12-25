---
name: REVEAL Registry Risk Score 2.0 for Pulmonary Arterial Hypertension (PAH)
description: Predicts 1-year survival in patients with WHO Group 1 pulmonary arterial hypertension using 13 clinical, hemodynamic, and laboratory variables.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: reveal_score
    type: integer
    description: Total REVEAL 2.0 risk score (range approximately -3 to 20)
  - name: risk_category
    type: string
    description: Risk category - Low (score ≤6), Intermediate (score 7-8), or High (score ≥9)
  - name: one_year_survival_estimate
    type: string
    description: Estimated 1-year survival based on risk category
---

# REVEAL Registry Risk Score 2.0 for Pulmonary Arterial Hypertension (PAH)

## Description
The REVEAL Registry Risk Score 2.0 is a validated prognostic tool that predicts 1-year survival in patients with WHO Group 1 pulmonary arterial hypertension (PAH). It integrates 13 variables spanning demographics, functional status, hemodynamics, laboratory values, and imaging findings into a single point-based risk score.

## Clinical Use Case
This calculator is used in the outpatient or inpatient setting for patients with recently diagnosed (<3 months ago) or established WHO Group 1 PAH to:
- Stratify patients into low, intermediate, or high risk of 1-year mortality
- Guide treatment intensification decisions
- Inform referral to PAH specialty centers and lung transplant evaluation
- Facilitate goal-oriented, risk-based management strategies

## Calculation Steps
The REVEAL 2.0 score is calculated by summing points from 13 variables:

| Variable | Condition | Points |
|---|---|---|
| WHO Group 1 Subgroup | Portopulmonary HTN | +3 |
| | Familial PAH | +2 |
| | Associated PAH-CTD | +1 |
| | Other (including Idiopathic) | 0 |
| Male age >60 years | Yes | +2 |
| | No | 0 |
| eGFR <60 or renal insufficiency | Yes | +1 |
| | No | 0 |
| NYHA/WHO Functional Class | I | -1 |
| | II | 0 |
| | III | +1 |
| | IV | +2 |
| Systolic BP | <110 mmHg | +1 |
| | ≥110 mmHg | 0 |
| Heart rate | >96 bpm | +1 |
| | ≤96 bpm | 0 |
| Hospitalization within 6 months | Yes | +1 |
| | No | 0 |
| 6-minute walk distance | ≥440 m | -2 |
| | 320 to <440 m | -1 |
| | 165 to <320 m | 0 |
| | <165 m | +1 |
| BNP (pg/mL) | <50 | -2 |
| | 50 to <200 | 0 |
| | 200 to <800 | +1 |
| | ≥800 | +2 |
| Pericardial effusion on echo | Yes | +1 |
| | No | 0 |
| DLCO | <40% predicted | +1 |
| | ≥40% predicted | 0 |
| Mean RAP >20 mmHg (within 1 year) | Yes | +1 |
| | No | 0 |
| PVR <5 Wood units | Yes | -1 |
| | No | 0 |

**Risk Categories:**
- Low risk: Score ≤6
- Intermediate risk: Score 7–8
- High risk: Score ≥9

## Interpretation
- **Low risk (≤6):** Estimated 1-year survival >95%. Continue current therapy with routine monitoring.
- **Intermediate risk (7–8):** Estimated 1-year survival ~90–95%. Consider treatment intensification and closer follow-up.
- **High risk (≥9):** Estimated 1-year survival <90%. Urgent referral to PAH specialty center, multidisciplinary evaluation, lung transplant consideration, and aggressive treatment intensification warranted.

Per 2022 ESC/ERS Guidelines, REVEAL scores >10 are appropriate for lung transplant listing if the patient is on therapy consistent with standard of care.

## References
1. Benza RL, et al. The REVEAL Risk Score Calculator 2.0 and Comparison with Current Guidelines. Chest. 2019;155(2):325-337. doi:10.1016/j.chest.2018.09.018
2. Benza RL, et al. Development and Validation of an Abridged Version of the REVEAL 2.0 Risk Score Calculator (REVEAL Lite 2). Chest. 2021;159(1):337-346.
3. MDCalc: https://www.mdcalc.com/calc/10071/reveal-registry-risk-score-pulmonary-arterial-hypertension-pah

## How to Run
bash
python "REVEAL Registry Risk Score 2.0 for Pulmonary Arterial Hypertension (PAH)/scripts/main.py" --patient_id <PATIENT_ID>
