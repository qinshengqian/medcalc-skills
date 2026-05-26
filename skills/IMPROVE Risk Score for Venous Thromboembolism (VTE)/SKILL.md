---
name: IMPROVE Risk Score for Venous Thromboembolism (VTE)
description: Predicts 3-month risk of acute venous thromboembolism (VTE) in hospitalized medical patients
inputs:
  - name: prior_vte
    type: boolean
    description: Previous venous thromboembolism (DVT or PE)
  - name: known_thrombophilia
    type: boolean
    description: Known thrombophilia (e.g., Factor V Leiden, antiphospholipid syndrome)
  - name: current_paralysis
    type: boolean
    description: Current lower-limb paralysis (e.g., from stroke, spinal cord injury)
  - name: current_cancer
    type: boolean
    description: Active/current cancer diagnosis
  - name: immobilized_7_days
    type: boolean
    description: Immobilized for 7 or more days immediately prior to and during hospital admission
  - name: icu_ccu_stay
    type: boolean
    description: Admission to ICU or CCU
  - name: age_gt_60
    type: boolean
    description: Age greater than 60 years
outputs:
  - name: improve_score
    type: integer
    description: Total IMPROVE VTE Risk Score (0-10)
  - name: vte_risk_category
    type: string
    description: Risk category based on score (Low: <2, High: >=2)
  - name: estimated_3month_risk
    type: string
    description: Estimated 3-month VTE risk based on score
---

# IMPROVE Risk Score for Venous Thromboembolism (VTE)

## Description
The IMPROVE (International Medical Prevention Registry on Venous Thromboembolism) Risk Score predicts the 3-month risk of acute venous thromboembolism (VTE) in hospitalized medical patients. It is a validated clinical prediction tool that helps guide decisions about VTE prophylaxis.

## Clinical Use Case
This score is used at hospital admission for medical (non-surgical) patients to assess their baseline risk of developing venous thromboembolism during or after their hospital stay. It helps clinicians determine whether pharmacologic or mechanical VTE prophylaxis is warranted.

## Calculation Steps
The IMPROVE VTE Risk Score is calculated by summing points for the following risk factors:

| Risk Factor | Points |
|---|---|
| Previous VTE | +3 |
| Known thrombophilia | +2 |
| Current lower-limb paralysis | +2 |
| Current cancer | +2 |
| Immobilized ≥7 days (prior to and during admission) | +1 |
| ICU/CCU stay | +1 |
| Age >60 years | +1 |

**Total Score Range: 0–10**

## Interpretation

### Risk Stratification
- **Score <2 (Low Risk):** Pharmacologic thromboprophylaxis is not warranted. Early ambulation with or without mechanical prophylaxis may be appropriate.
- **Score ≥2 (High Risk):** Start appropriate pharmacologic (e.g., low molecular weight heparin) or mechanical (e.g., compression stockings, intermittent pneumatic compression) prophylaxis. Evaluate for and weigh the risk of bleeding, considering the IMPROVE Bleeding Risk Score.

### Estimated 3-Month VTE Risk by Score
| Score | Approximate 3-Month VTE Risk |
|---|---|
| 0 | 0.4% |
| 1 | 0.7% |
| 2 | 1.0% |
| 3 | 1.6% |
| 4 | 2.8% |
| 5 | 4.0% |
| 6–7 | 6.0–8.0% |
| 8–10 | >8.0% |

## How to Run
bash
python "IMPROVE Risk Score for Venous Thromboembolism (VTE)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Spyropoulos AC, Anderson FA Jr, FitzGerald G, et al. Predictive and associative models to identify hospitalized medical patients at risk for VTE. Chest. 2011;140(3):706-713.
2. Mahan CE, Liu Y, Turpie AG, et al. External validation of a risk assessment model for venous thromboembolism in the hospitalised acutely-ill medical patient (IMPROVE). Thromb Haemost. 2014;112:692-699.
3. MDCalc: IMPROVE Risk Score for Venous Thromboembolism (VTE). https://www.mdcalc.com/calc/10349/improve-risk-score-venous-thromboembolism-vte