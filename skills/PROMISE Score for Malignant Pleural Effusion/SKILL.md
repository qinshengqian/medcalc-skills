---
name: PROMISE Score for Malignant Pleural Effusion
description: Predicts 3-month mortality in patients with malignant pleural effusion using clinical variables (hemoglobin, WBC, CRP, ECOG, cancer type, prior chemo/radiotherapy).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: clinical_promise_score
    type: integer
    description: The total Clinical PROMISE Score (0-28)
  - name: mortality_risk_category
    type: string
    description: 3-month mortality risk category based on score (<25%, 25-50%, >50%)
---

# PROMISE Score for Malignant Pleural Effusion

## Description
The PROMISE (Pleural Response Markers to Predict Survival) Score is a validated prognostic model that predicts 3-month mortality in patients with malignant pleural effusion. The Clinical PROMISE Score uses seven readily available clinical variables to stratify patients into mortality risk groups, helping guide decisions about pleural interventions (e.g., pleurodesis vs. indwelling pleural catheter).

## Clinical Use Case
This score is used when a patient has been diagnosed with a malignant pleural effusion and the clinician needs to estimate short-term (3-month) survival to guide the aggressiveness of pleural interventions. Patients with lower mortality risk may benefit from more definitive interventions like pleurodesis, while those with higher mortality risk may be better served by symptom-focused approaches like indwelling pleural catheters.

## Calculation Steps

### Variable Scoring

1. **Hemoglobin (g/dL)**
   - ≥16: 0 points
   - 14 to <16: 1 point
   - 12 to <14: 2 points
   - 10 to <12: 4 points
   - <10: 6 points

2. **Serum WBC Count (10⁹ cells/L)**
   - <4: 0 points
   - 4 to <6.3: 1 point
   - 6.3 to <10: 2 points
   - 10 to <15.8: 4 points
   - ≥15.8: 6 points

3. **C-reactive protein (mg/L)**
   - <3: 0 points
   - 3 to <10: 1 point
   - 10 to <32: 2 points
   - 32 to <100: 4 points
   - ≥100: 6 points

4. **ECOG Performance Status**
   - 0-1: 0 points
   - 2-4: 4 points

5. **Cancer Type**
   - Mesothelioma: 4 points
   - All other types / Lung: 0 points

6. **Previous Chemotherapy**
   - No: 0 points
   - Yes: 2 points

7. **Previous Radiotherapy**
   - No: 0 points
   - Yes: 2 points

### Total Score
Sum all individual variable points. Maximum score = 30.

### Risk Stratification
- Score 0-20: <25% 3-month mortality (Group 1/Category A)
- Score 21-27: 25-50% 3-month mortality (Group 2/Category B-C)
- Score 28+: >50% 3-month mortality (Group 3/Category D)

## Interpretation
- **Low risk (<25%)**: Consider more definitive interventions such as pleurodesis, as the patient is likely to survive long enough to benefit.
- **Intermediate risk (25-50%)**: Shared decision-making; consider patient preferences, symptom burden, and functional trajectory.
- **High risk (>50%)**: Prioritize symptom palliation with less invasive approaches such as indwelling pleural catheters; avoid aggressive interventions that may impair quality of life.

## References
- Psallidas I, et al. Development of response markers for malignant pleural effusion. Lancet Oncol. 2018;19(9):1254-1263.
- MCalc: PROMISE Score for Malignant Pleural Effusion. https://www.mdcalc.com/calc/10096/promise-score-malignant-pleural-effusion

## How to Run
bash
python "PROMISE Score for Malignant Pleural Effusion/scripts/main.py" --patient_id <PATIENT_ID>
