---
name: IMPROVE Bleeding Risk Score
description: Evaluates bleeding risk at hospital admission to calculate the probability of major and clinically important bleeding from hospital admission to 14 days after admission.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: score
    type: float
    description: Total IMPROVE Bleeding Risk Score
  - name: risk_category
    type: string
    description: Risk stratification (Low risk <7 or High risk >=7)
---

# IMPROVE Bleeding Risk Score

## Description
The IMPROVE Bleeding Risk Score is a validated clinical prediction rule that evaluates bleeding risk at hospital admission for acutely ill medical patients. It calculates the probability of major and clinically important bleeding from hospital admission to 14 days after admission.

## Clinical Use Case
This score is used when considering venous thromboembolism (VTE) prophylaxis in hospitalized medical patients. It helps clinicians weigh the bleeding risk against the thrombotic risk when deciding between pharmacologic and mechanical prophylaxis strategies. It should be used in tandem with the IMPROVE or IMPROVEDD Risk Score for VTE.

## Calculation Steps
The score is computed by summing points from the following variables:

| Variable | Criteria | Points |
|---|---|---|
| Age | <40 years | 0 |
| | 40-84 years | +1.5 |
| | >=85 years | +3.5 |
| Gender | Female | 0 |
| | Male | +1 |
| Renal function (GFR) | >=60 mL/min/1.73m2 | 0 |
| | 30-59 mL/min/1.73m2 | +1 |
| | <30 mL/min/1.73m2 | +2.5 |
| Current cancer | No | 0 |
| | Yes (active malignancy within last 6 months) | +2 |
| Rheumatic disease | No | 0 |
| | Yes | +2 |
| Central venous catheter | No | 0 |
| | Yes | +2 |
| ICU/CCU admission | No | 0 |
| | Yes | +2.5 |
| Hepatic failure (INR >1.5) | No | 0 |
| | Yes | +2.5 |
| Platelet count | >=50 x 10^9/L | 0 |
| | <50 x 10^9/L | +4 |
| Bleeding in 3 months before admission | No | 0 |
| | Yes | +4 |
| Active gastroduodenal ulcer | No | 0 |
| | Yes | +4.5 |

## Interpretation
- **Score <7**: Low bleeding risk - Proceed with anticoagulation therapy, if indicated, and routine monitoring.
- **Score >=7**: High bleeding risk - Avoid anticoagulants where possible; consider non-pharmacologic interventions; if anticoagulation remains necessary, address modifiable bleeding risk factors and closely monitor for bleeding events.

A score of <7 corresponds to approximately 1.5% risk of major and clinically relevant bleeding, while a score of >=7 indicates significantly higher bleeding risk.

## How to Run
bash
python "IMPROVE Bleeding Risk Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Decousus H, et al. Factors at admission associated with bleeding risk in medical patients: findings from the IMPROVE investigators. Chest. 2011;139(1):69-79.
- Rosenberg DJ, et al. External validation of the IMPROVE bleeding risk assessment score in hospitalized medical patients. Thromb Res. 2016;140:61-66.