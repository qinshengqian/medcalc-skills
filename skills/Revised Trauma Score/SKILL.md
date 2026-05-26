---
name: Revised Trauma Score
description: Calculates the Revised Trauma Score (RTS) based on GCS, systolic blood pressure, and respiratory rate to quantify physiologic severity in trauma patients.
inputs:
  - name: gcs
    type: integer
    description: Glasgow Coma Scale total score (3-15)
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
outputs:
  - name: rts
    type: float
    description: Revised Trauma Score (0-7.8408)
  - name: gcs_coded
    type: integer
    description: Coded value for GCS component
  - name: sbp_coded
    type: integer
    description: Coded value for systolic BP component
  - name: rr_coded
    type: integer
    description: Coded value for respiratory rate component
---

# Revised Trauma Score

## Description
The Revised Trauma Score (RTS) is a physiologic scoring system used to quantify the severity of injury in trauma patients. It integrates three key physiologic parameters: Glasgow Coma Scale (GCS), systolic blood pressure (SBP), and respiratory rate (RR). Each parameter is assigned a coded value, and the RTS is calculated as a weighted sum of these coded values.

## Clinical Use Case
The RTS is widely used in trauma assessment to:
- Rapidly triage trauma patients in the field and emergency department
- Predict mortality risk and guide resource allocation
- Track physiologic trajectory over time
- Complement anatomic injury scores (e.g., ISS) for comprehensive trauma assessment

## Calculation Steps

### Step 1: Assign Coded Values

| GCS Score | Coded Value | SBP (mmHg) | Coded Value | RR (breaths/min) | Coded Value |
|-----------|-------------|------------|-------------|-------------------|-------------|
| 13–15     | 4           | >89        | 4           | 10–29             | 4           |
| 9–12      | 3           | 76–89      | 3           | >29               | 3           |
| 6–8       | 2           | 50–75      | 2           | 6–9               | 2           |
| 4–5       | 1           | 1–49       | 1           | 1–5               | 1           |
| 3         | 0           | 0          | 0           | 0                 | 0           |

### Step 2: Calculate RTS

RTS = 0.9368 × GCS_coded + 0.7326 × SBP_coded + 0.2908 × RR_coded

- Maximum RTS = 0.9368×4 + 0.7326×4 + 0.2908×4 = 7.8408
- Minimum RTS = 0

## Interpretation

| RTS Range | Severity | Interpretation |
|-----------|----------|---------------|
| 7.84      | Normal   | All physiologic parameters within normal coded range |
| 6–7.84    | Moderate | Some physiologic derangement; monitor closely |
| 4–6       | Severe   | Significant physiologic compromise; aggressive intervention likely needed |
| <4        | Critical | Life-threatening physiologic derangement; highest mortality risk |

- RTS ≤ 10.5 (on the original unweighted TS scale) or low coded values suggest the need for transfer to a trauma center.
- An RTS < 7.84 indicates some degree of physiologic abnormality warranting close monitoring.
- Mortality increases significantly as RTS decreases.

## How to Run

bash
python "Revised Trauma Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Champion HR, Sacco WJ, Copes WS, et al. A revision of the Trauma Score. J Trauma. 1989;29(5):623-629.
2. Advanced Trauma Life Support (ATLS) Student Course Manual, 10th Edition. American College of Surgeons.