---
name: ATRIA Bleeding Risk Score
description: Estimates the risk of major bleeding for patients with atrial fibrillation on warfarin anticoagulation
inputs:
  - name: anemia
    type: boolean
    description: Hemoglobin <13 g/dL (Male) or <12 g/dL (Female)
  - name: severe_renal_disease
    type: boolean
    description: eGFR <30 mL/min/1.73m2 or dialysis-dependent
  - name: age_ge_75
    type: boolean
    description: Age >=75 years
  - name: prior_hemorrhage
    type: boolean
    description: Any prior hemorrhage diagnosis (e.g., GI bleed, intracranial hemorrhage)
  - name: hypertension
    type: boolean
    description: History of hypertension
outputs:
  - name: atria_score
    type: integer
    description: Total ATRIA score (0-10)
  - name: risk_category
    type: string
    description: Bleeding risk category (Low/Intermediate/High)
  - name: annual_bleeding_risk
    type: float
    description: Estimated annual risk of major hemorrhage
---

# ATRIA Bleeding Risk Score

## Description
The ATRIA (Anticoagulation and Risk Factors In Atrial Fibrillation) Bleeding Risk Score is a clinical prediction rule for estimating the risk of major bleeding in patients with atrial fibrillation who are on warfarin anticoagulation. It was developed and validated in a large cohort of patients with atrial fibrillation.

## Clinical Use Case
Use this score to assess bleeding risk in patients with atrial fibrillation who are being considered for or are currently on warfarin therapy. It helps weigh the risks and benefits of anticoagulation, particularly when comparing warfarin against other anticoagulant options (e.g., DOACs).

## Calculation Steps
1. **Anemia**: Hemoglobin <13 g/dL (Male) or <12 g/dL (Female) → +3 points
2. **Severe Renal Disease**: eGFR <30 mL/min/1.73m² or dialysis-dependent → +3 points
3. **Age ≥75 years** → +2 points
4. **Prior Hemorrhage**: Any prior hemorrhage diagnosis (e.g., GI bleed, intracranial hemorrhage) → +1 point
5. **Hypertension**: History of hypertension → +1 point

Sum all points to obtain the total ATRIA score (range 0–10).

## Interpretation
| Score | Risk Category | Annual Major Hemorrhage Rate |
|-------|--------------|------------------------------|
| <4 | Low Risk | ~0.8% |
| 4 | Intermediate Risk | ~2.6% |
| >4 | High Risk | ~5.8% |

- **Low risk**: Reasonable to start warfarin; benefits generally outweigh risks.
- **Intermediate risk**: Careful consideration of risks vs. benefits; close monitoring recommended.
- **High risk**: Significant bleeding risk; alternative strategies or enhanced monitoring may be warranted.

## References
- Fang MC, et al. A new risk scheme to predict warfarin-associated hemorrhage: The ATRIA (Anticoagulation and Risk Factors In Atrial Fibrillation) Study. J Am Coll Cardiol. 2011;58(4):395-401.

## How to Run
bash
python "ATRIA Bleeding Risk Score/scripts/main.py" --patient_id <PATIENT_ID>
