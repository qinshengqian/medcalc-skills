---
name: ABC Score for Massive Transfusion
description: Assesses the need for massive transfusion in trauma patients based on systolic blood pressure, heart rate, FAST exam results, and mechanism of injury.
inputs:
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: fast_positive
    type: boolean
    description: Whether FAST (Focused Assessment with Sonography for Trauma) exam is positive
  - name: penetrating_mechanism
    type: boolean
    description: Whether the injury mechanism is penetrating (vs blunt)
outputs:
  - name: abc_score
    type: integer
    description: Total ABC Score (0-4)
  - name: risk_level
    type: string
    description: Risk level for massive transfusion (Low or High)
---

# ABC Score for Massive Transfusion

## Description
The Assessment of Blood Consumption (ABC) Score is a rapid, simple scoring system used to predict the need for massive transfusion in trauma patients. Massive transfusion is defined as the need for ≥10 units of packed red blood cells within the first 24 hours of hospital admission.

## Clinical Use Case
This score is used in the emergency department or trauma bay for patients presenting with traumatic injuries who may require massive transfusion protocol activation. It is designed to be quickly calculated with immediately available clinical data.

## Calculation Steps
The ABC Score assigns 1 point for each of the following criteria:

| Criterion | Threshold | Points |
|-----------|-----------|--------|
| Systolic Blood Pressure | ≤ 90 mmHg | 1 |
| Heart Rate | ≥ 120 bpm | 1 |
| FAST Exam | Positive | 1 |
| Mechanism of Injury | Penetrating | 1 |

**Total Score = Sum of all criteria (0-4)**

## Interpretation
- **Score ≥ 2**: High risk for massive transfusion → Activate Massive Transfusion Protocol
- **Score < 2**: Low risk for massive transfusion → Standard transfusion approach

A score of 2 or more has been validated as a predictor of the need for massive transfusion with good sensitivity and specificity.

## References
- Nunez TC, et al. Creation, implementation, and maturation of a massive transfusion protocol for the exsanguinating trauma patient. J Trauma. 2010;68(6):1498-1505.
- Cotton BA, et al. The Assessments of Blood Consumption (ABC) Score: A Simple, Rapid, and Accurate Prediction of Massive Transfusion. J Trauma. 2008;64(3):624-628.

## How to Run
bash
python "ABC Score for Massive Transfusion/scripts/main.py" --patient_id <PATIENT_ID>
