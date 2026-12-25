---
name: Cardiac Anesthesia Risk Evaluation Score (CARE)
description: Predicts perioperative mortality risk after cardiac surgery using an additive score of 12 clinical risk factors.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: care_score
    type: integer
    description: Total CARE score (0-12 range)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, High, Very High)
  - name: estimated_mortality
    type: string
    description: Estimated perioperative mortality range
---

# Cardiac Anesthesia Risk Evaluation Score (CARE)

## Description
The CARE Score (Dupuis et al., 2004) is a simple additive scoring system designed to predict perioperative mortality after cardiac surgery. It assigns 1 point for each of 12 independent risk factors present, yielding a total score from 0 to 12.

## Clinical Use Case
Used in preoperative assessment of patients undergoing cardiac surgery (including valve replacement, CABG, and combined procedures) to estimate perioperative mortality risk and guide shared decision-making regarding surgical vs. transcatheter approaches.

## Calculation Steps
Assign 1 point for each risk factor present:

| # | Risk Factor | Criteria |
|---|-------------|----------|
| 1 | Age ≥ 70 years | Patient age at time of surgery |
| 2 | LVEF < 35% | Left ventricular ejection fraction below 35% |
| 3 | Emergency surgery | Surgery performed on an emergency basis |
| 4 | Reoperation | Prior cardiac surgery requiring reoperation |
| 5 | Preoperative IABP | Intra-aortic balloon pump placed preoperatively |
| 6 | Renal failure | Creatinine ≥ 180 μmol/L (≈2.0 mg/dL) or on dialysis |
| 7 | Active endocarditis | Active infective endocarditis at time of surgery |
| 8 | Critical preoperative state | Any of: VT/VF, cardiac massage, mechanical ventilation, inotropic support, or IABP |
| 9 | Severe aortic stenosis | AVA ≤ 1.0 cm² or mean gradient ≥ 50 mmHg |
| 10 | Severe mitral regurgitation | MR grade 3-4/4 |
| 11 | Combined procedure | CABG + valve procedure performed together |
| 12 | Pulmonary hypertension | Systolic PAP ≥ 60 mmHg |

**Total CARE Score** = Sum of all points (0–12)

## Interpretation

| CARE Score | Risk Category | Estimated Mortality |
|------------|---------------|---------------------|
| 0–1 | Low | 0.4–1.1% |
| 2–3 | Intermediate | 4.5–6.8% |
| 4–5 | High | 11.4–18.4% |
| ≥6 | Very High | >30% |

## References
- Dupuis JY, Wang F, Nathan H, et al. The Cardiac Anesthesia Risk Evaluation score: a clinically useful predictor of mortality and morbidity after cardiac surgery. Anesthesiology. 2001;94(2):267-277.
- Dupuis JY. The CARE score: a simple, evidence-based approach to cardiac surgical risk assessment. Can J Cardiol. 2004;20(Suppl B):13B-17B.

## How to Run

python "Cardiac Anesthesia Risk Evaluation Score (CARE)/scripts/main.py" --patient_id <PATIENT_ID>
