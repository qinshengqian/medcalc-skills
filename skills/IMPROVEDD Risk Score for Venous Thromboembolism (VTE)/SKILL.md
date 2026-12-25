---
name: IMPROVEDD Risk Score for Venous Thromboembolism (VTE)
description: Predicts risk of VTE in hospitalized medical patients, adding D-dimer to the IMPROVE Risk Score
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
  - name: d_dimer_ge_2x_uln
    type: boolean
    description: D-dimer level greater than or equal to 2 times the upper limit of normal
outputs:
  - name: improvedd_score
    type: integer
    description: Total IMPROVEDD VTE Risk Score (0-12)
  - name: vte_risk_category
    type: string
    description: Risk category based on score (Low: <2, High: >=2)
  - name: estimated_42day_risk
    type: string
    description: Estimated 42-day VTE risk based on score
  - name: estimated_77day_risk
    type: string
    description: Estimated 77-day VTE risk based on score
---

# IMPROVEDD Risk Score for Venous Thromboembolism (VTE)

## Description
The IMPROVEDD Risk Score is a modification of the IMPROVE VTE Risk Score that incorporates D-dimer levels to improve venous thromboembolism risk stratification in hospitalized, medically ill patients. It predicts the 42-day and 77-day risk of acute VTE.

## Clinical Use Case
This score is used at hospital admission for medical (non-surgical) patients to assess their baseline risk of developing venous thromboembolism during or after their hospital stay. The addition of D-dimer to the original IMPROVE score enhances risk discrimination, particularly for patients with elevated fibrin degradation products. It helps clinicians determine whether pharmacologic or mechanical VTE prophylaxis is warranted.

## Calculation Steps
The IMPROVEDD VTE Risk Score is calculated by summing points for the following risk factors:

| Risk Factor | Points |
|---|---|
| Previous VTE | +3 |
| Known thrombophilia | +2 |
| Current lower-limb paralysis | +2 |
| Current cancer | +2 |
| Immobilized ≥7 days (prior to and during admission) | +1 |
| ICU/CCU stay | +1 |
| Age >60 years | +1 |
| D-dimer ≥2x ULN | +2 |

**Total Score Range: 0–12**

## Interpretation

### Risk Stratification
- **Score <2 (Low Risk):** Pharmacologic thromboprophylaxis is not warranted. Early ambulation with or without mechanical prophylaxis may be appropriate.
- **Score ≥2 (High Risk):** Start appropriate pharmacologic (e.g., low molecular weight heparin) or mechanical (e.g., compression stockings, intermittent pneumatic compression) prophylaxis. Evaluate for and weigh the risk of bleeding, considering the IMPROVE Bleeding Risk Score.

### Estimated VTE Risk by Score
| Score | Approximate 42-day VTE Risk | Approximate 77-day VTE Risk |
|---|---|---|
| 0 | 0.4% | 0.5% |
| 1 | ~0.7% | ~0.8% |
| 2 | ~1.0% | ~1.2% |
| 3 | ~1.5% | ~2.0% |
| 4 | ~2.5% | ~3.5% |
| 5 | ~4.0% | ~5.0% |
| 6 | ~6.0% | ~7.0% |
| 7 | ~8.0% | ~9.0% |
| ≥8 | >8.0% | >10% |

## How to Run
bash
python "IMPROVEDD Risk Score for Venous Thromboembolism (VTE)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Gibson CM, Spyropoulos AC, Cohen AT, et al. The IMPROVEDD VTE Risk Score: Incorporation of D-Dimer into the IMPROVE Score to Improve Venous Thromboembolism Risk Stratification. Thromb Haemost. 2017;117(12):2268-2276.
2. Spyropoulos AC, Anderson FA Jr, FitzGerald G, et al. Predictive and associative models to identify hospitalized medical patients at risk for VTE. Chest. 2011;140(3):706-713.
3. MDCalc: IMPROVEDD Risk Score for Venous Thromboembolism (VTE). https://www.mdcalc.com/calc/10350/improvedd-risk-score-venous-thromboembolism-vte