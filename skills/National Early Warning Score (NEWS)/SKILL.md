---
name: National Early Warning Score (NEWS)
description: The National Early Warning Score (NEWS) is a tool used to standardize the assessment of acute illness severity. It is based on a simple scoring system in which a score is allocated to physiological measurements already recorded in routine practice.
inputs:
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: spo2
    type: integer
    description: Oxygen saturation percentage
  - name: supplemental_oxygen
    type: boolean
    description: Whether the patient is on supplemental oxygen
  - name: temperature
    type: float
    description: Body temperature in Celsius
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: consciousness
    type: string
    description: Level of consciousness using AVPU scale (Alert, Voice, Pain, Unresponsive)
outputs:
  - name: news_score
    type: integer
    description: Total NEWS score (0-20)
  - name: risk_category
    type: string
    description: Risk category (Low, Medium, High)
---

# National Early Warning Score (NEWS)

## Description
The National Early Warning Score (NEWS) is a bedside tracking and response system developed by the Royal College of Physicians (RCP) to standardize the assessment of acute illness severity. It uses six physiological parameters plus a seventh parameter for supplemental oxygen to generate an aggregate score.

## Clinical Use Case
NEWS is used in hospitals to identify clinical deterioration in patients. It helps clinicians determine the urgency of the clinical response needed and whether escalation of care is required. It is particularly useful in emergency departments, medical assessment units, and general wards.

## Calculation Steps

### Step 1: Score each physiological parameter

**Respiratory Rate (breaths/min):**
- ≤8: 3 points
- 9-11: 1 point
- 12-20: 0 points
- 21-24: 2 points
- ≥25: 3 points

**SpO2 (%):**
- ≤91: 3 points
- 92-93: 2 points
- 94-95: 1 point
- ≥96: 0 points

**Supplemental Oxygen:**
- Yes: 2 points
- No: 0 points

**Temperature (°C):**
- ≤35.0: 3 points
- 35.1-36.0: 1 point
- 36.1-38.0: 0 points
- 38.1-39.0: 1 point
- ≥39.1: 2 points

**Systolic BP (mmHg):**
- ≤90: 3 points
- 91-100: 2 points
- 101-110: 1 point
- 111-219: 0 points
- ≥220: 3 points

**Heart Rate (bpm):**
- ≤40: 3 points
- 41-50: 1 point
- 51-90: 0 points
- 91-110: 1 point
- 111-130: 2 points
- ≥131: 3 points

**Consciousness (AVPU):**
- Alert (A): 0 points
- Voice (V): 3 points
- Pain (P): 3 points
- Unresponsive (U): 3 points

### Step 2: Sum all scores
Total NEWS = RR score + SpO2 score + O2 score + Temp score + SBP score + HR score + Consciousness score

### Step 3: Interpret the result
- **0**: Low risk - routine clinical assessment
- **1-4**: Low risk - urgent ward-based review; may require urgent ward-based care
- **5-6**: Medium risk - urgent ward-based review; may require transfer to higher level of care
- **≥7**: High risk - emergency assessment by critical care team; transfer to higher level of care likely

A single score of 3 in any parameter also triggers an urgent ward-based review.

## Interpretation
- **Low Risk (0-4)**: Routine monitoring continued. Score 0 requires standard monitoring. Score 1-4 requires increased monitoring frequency.
- **Medium Risk (5-6)**: Urgent ward-based review needed. Transfer to a higher level of care may be required. Monitoring at least hourly.
- **High Risk (≥7)**: Emergency assessment by a critical care team. Transfer to a higher level of care is likely needed. Continuous monitoring.

## References
- Royal College of Physicians. National Early Warning Score (NEWS) 2: Standardising the assessment of acute-illness severity in the NHS. London: RCP, 2017.
- NEWS was originally developed by the RCP in 2012 and updated to NEWS2 in 2017.

## How to Run
bash
python "National Early Warning Score (NEWS)/scripts/main.py" --patient_id <PATIENT_ID>
