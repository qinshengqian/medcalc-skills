---
name: Hypoglycemia Risk Score
description: Predicts 12-month risk of hypoglycemic episodes in T2DM patients based on history of ED or hospital admissions due to hypoglycemia.
inputs:
  - name: prior_hypoglycemia_events
    type: integer
    description: Number of prior ED visits or hospital admissions where hypoglycemia was the primary diagnosis
outputs:
  - name: risk_score
    type: integer
    description: Hypoglycemia Risk Score (0, 1, or 2)
  - name: risk_category
    type: string
    description: 12-month hypoglycemia risk category (Low, Moderate, or High)
---

# Hypoglycemia Risk Score

## Description
The Hypoglycemia Risk Score is a validated clinical tool that predicts the 12-month risk of hypoglycemic episodes in patients with type 2 diabetes mellitus (T2DM). It uses the patient's history of emergency department (ED) visits or hospital admissions due to hypoglycemia to stratify risk.

## Clinical Use Case
This score is used when:
- Evaluating a T2DM patient's hypoglycemia risk before intensifying glycemic therapy
- Determining appropriate A1C targets based on hypoglycemia risk
- Deciding whether targeted interventions (e.g., simplified medication regimens, continuous glucose monitoring, addressing psychosocial factors) are warranted
- Assessing patients on insulin or sulfonylureas who may be at risk for nocturnal or asymptomatic hypoglycemia

## Calculation Steps
1. Determine the number of prior ED visits or hospital admissions where hypoglycemia was the **primary** diagnosis (principal diagnosis in hospital or primary diagnosis in ED). **Important:** Only visits where hypoglycemia is the primary/principal diagnosis count — mentions of hypoglycemia in chief complaints, present illness, or as a secondary diagnosis do NOT qualify
2. Assign the risk score based on the following table:

| Prior Hypoglycemia Events | Score |
|--------------------------|-------|
| 0                         | 0     |
| 1-2                       | 1     |
| ≥3                        | 2     |

3. Map the score to a risk category:

| Score | Risk Category |
|-------|---------------|
| 0     | Low           |
| 1     | Moderate      |
| 2     | High          |

## Interpretation
- **Low Risk (Score 0)**: No prior hypoglycemia-related ED/hospital visits. The 12-month risk of significant hypoglycemia is low. Standard monitoring and glycemic management are appropriate.
- **Moderate Risk (Score 1)**: 1-2 prior hypoglycemia-related ED/hospital visits. Consider targeted interventions such as CGM, medication regimen simplification, and patient education.
- **High Risk (Score 2)**: ≥3 prior hypoglycemia-related ED/hospital visits. High priority for intensive intervention including simplified regimens, CGM, addressing psychosocial/socioeconomic factors, and less aggressive A1C targets.

## How to Run
bash
python "Hypoglycemia Risk Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Karter AJ, et al. Validation of a Hypoglycemia Risk Stratification Tool. PMC. 2023.
- MDCalc: https://www.mdcalc.com/calc/4031/hypoglycemia-risk-score
- ADA Standards of Care 2025 - Section 6: Glycemic Goals and Hypoglycemia