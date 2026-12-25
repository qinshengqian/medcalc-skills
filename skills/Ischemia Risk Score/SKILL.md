---
name: Ischemia Risk Score
description: Determines a patient's probability of having myocardial ischemia on SPECT MPI from pre-test features, categorizing as Low, Intermediate, or High likelihood.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: sex
    type: string
    description: Patient sex (Male/Female)
  - name: known_cad
    type: boolean
    description: Known coronary artery disease (prior MI, PCI, CABG, or angiographic evidence)
  - name: typical_chest_pain
    type: boolean
    description: Presence of typical anginal chest pain
  - name: abnormal_resting_ecg
    type: boolean
    description: Abnormal resting ECG (ST-T changes, LVH with repolarization, Q waves, LBBB, etc.)
  - name: exercise_stress
    type: boolean
    description: Whether exercise stress testing is being used (vs pharmacologic)
  - name: diabetes
    type: boolean
    description: Diabetes mellitus (type 1 or type 2)
  - name: hypertension
    type: boolean
    description: Hypertension diagnosis
  - name: dyslipidemia
    type: boolean
    description: Dyslipidemia diagnosis
  - name: inpatient
    type: boolean
    description: Whether patient is an inpatient at time of assessment
  - name: family_history_cad
    type: boolean
    description: Family history of premature coronary artery disease
  - name: current_smoker
    type: boolean
    description: Current smoker status
outputs:
  - name: ischemia_risk_score
    type: integer
    description: Total Ischemia Risk Score (0-13)
  - name: likelihood
    type: string
    description: Predicted likelihood of myocardial ischemia on SPECT MPI (Low/Intermediate/High)
---

# Ischemia Risk Score

## Description
The ISCHEMIA risk score was developed to determine a patient's probability of having myocardial ischemia on SPECT MPI from pre-test features. The model was derived from 15,186 patients and validated using 2,995 patients from a different center (Miller et al., J Nucl Cardiol, 2022).

## Clinical Use Case
This score is used in preoperative cardiac risk assessment when a patient has poor functional capacity (DASI < 34 or inability to achieve ≥4 METs) and additional risk factors that raise concern for underlying coronary artery disease. It helps determine whether further cardiac testing (e.g., stress imaging) or cardiology consultation is warranted before non-cardiac surgery.

## Calculation Steps
1. **Age**: +2 points if age ≥ 65, +0 otherwise
2. **Sex**: +1 point if Male
3. **Known CAD**: +2 points if known coronary artery disease
4. **Typical chest pain**: +1 point if typical anginal symptoms present
5. **Abnormal resting ECG**: +1 point if ECG shows abnormalities (LVH with repolarization, ST-T changes, Q waves, LBBB)
6. **Exercise stress**: +0 points if exercise stress used, +1 point if not (pharmacologic or not performed)
7. **Diabetes**: +1 point if diabetes mellitus present
8. **Hypertension**: +1 point if hypertension present
9. **Dyslipidemia**: +1 point if dyslipidemia present
10. **Inpatient**: +1 point if inpatient status
11. **Family history of CAD**: +1 point if family history of premature CAD
12. **Current smoker**: +1 point if current smoker

### Score Interpretation
| Score Range | Likelihood | Clinical Implication |
|-------------|------------|---------------------|
| 0–3 | Low | Ischemia unlikely; proceed with surgery |
| 4–6 | Intermediate | Consider further testing (stress imaging) or cardiology consultation |
| 7–13 | High | High probability of ischemia; cardiology referral and stress imaging recommended |

## Interpretation
- **Low likelihood**: No further cardiac testing needed; proceed with surgery with standard perioperative management.
- **Intermediate likelihood**: Consider pharmacologic stress testing or cardiology consultation to clarify risk before surgery.
- **High likelihood**: Strong indication for cardiology referral and stress imaging; consider coronary revascularization or medical optimization before surgery.

## References
- Miller RJH, et al. Development and validation of ischemia risk scores. J Nucl Cardiol. 2022 Apr 28. doi: 10.1007/s12350-022-02976-9. PMID: 35484468.
- QxMD Ischemia Risk Score Calculator: https://qxmd.com/calculate/calculator_849/ischemia-risk-score

## How to Run
bash
python Ischemia\ Risk\ Score/scripts/main.py --patient_id <PATIENT_ID>
