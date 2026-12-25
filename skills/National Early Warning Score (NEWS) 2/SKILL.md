---
name: National Early Warning Score (NEWS) 2
description: NEWS2 is an updated track-and-trigger system developed by the Royal College of Physicians (RCP) for the early detection of clinical deterioration. It uses seven physiological parameters with two SpO2 scoring scales and the ACVPU consciousness scale.
inputs:
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: spo2
    type: integer
    description: Oxygen saturation percentage
  - name: spo2_scale
    type: integer
    description: SpO2 scoring scale (1 = standard, 2 = hypercapnic respiratory failure/COPD)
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
    description: Level of consciousness using ACVPU scale (Alert, New Confusion, Voice, Pain, Unresponsive)
outputs:
  - name: news2_score
    type: integer
    description: Total NEWS2 score (0-20)
  - name: risk_category
    type: string
    description: Risk category (Low, Medium, High)
---

# National Early Warning Score (NEWS) 2

## Description
NEWS2 is the updated version of the National Early Warning Score, published by the Royal College of Physicians in 2017. It standardizes the assessment of acute illness severity across the NHS and incorporates two key changes from the original NEWS: (1) the ACVPU consciousness scale (adding 'New Confusion') and (2) two SpO2 scoring scales to accommodate patients with hypercapnic respiratory failure.

## Clinical Use Case
NEWS2 is used in hospitals to identify clinical deterioration in patients. It helps clinicians determine the urgency of the clinical response needed and whether escalation of care is required. It is the standard early warning score used across NHS England and is particularly important for:
- Emergency department triage and assessment
- Detecting sepsis and other acute deteriorations
- Determining escalation to critical care
- Patients with known hypercapnic respiratory failure (COPD) who require SpO2 Scale 2

## Calculation Steps

### Step 1: Score each physiological parameter

**Respiratory Rate (breaths/min):**
- ≤8: 3 points
- 9-11: 1 point
- 12-20: 0 points
- 21-24: 2 points
- ≥25: 3 points

**SpO2 Scale 1 (Standard - use for all patients WITHOUT hypercapnic respiratory failure):**
- ≤91%: 3 points
- 92-93%: 2 points
- 94-95%: 1 point
- ≥96%: 0 points

**SpO2 Scale 2 (Use for patients WITH hypercapnic respiratory failure, e.g., COPD):**
- ≤83%: 3 points
- 84-85%: 2 points
- 86-87%: 1 point
- 88-92%: 0 points (target saturation range)
- 93-94%: 1 point
- 95-96%: 2 points
- ≥97%: 3 points

**Supplemental Oxygen:**
- Yes (Air): 2 points
- No (Air): 0 points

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

**Consciousness (ACVPU - NEW2 uses ACVPU instead of AVPU):**
- Alert (A): 0 points
- New Confusion (C): 3 points
- Voice (V): 3 points
- Pain (P): 3 points
- Unresponsive (U): 3 points

### Step 2: Sum all scores
Total NEWS2 = RR score + SpO2 score + O2 score + Temp score + SBP score + HR score + Consciousness score

### Step 3: Interpret the result
- **0**: Low risk - routine clinical assessment
- **1-4**: Low risk - urgent ward-based review; may require urgent ward-based care
- **5-6**: Medium risk - urgent ward-based review; may require transfer to higher level of care
- **≥7**: High risk - emergency assessment by critical care team; transfer to higher level of care likely

A single score of 3 in any parameter also triggers an urgent ward-based review.

## Interpretation
- **Low Risk (0-4)**: Routine monitoring continued. Score 0 requires standard monitoring. Score 1-4 requires increased monitoring frequency (minimum 4-6 hourly).
- **Medium Risk (5-6)**: Urgent ward-based review needed. Transfer to a higher level of care may be required. Monitoring at least hourly.
- **High Risk (≥7)**: Emergency assessment by a critical care team. Transfer to a higher level of care is likely needed. Continuous monitoring. Consider escalation to ICU.

## Key Differences from NEWS (original)
1. **ACVPU instead of AVPU**: Adds 'New Confusion' (C) as a distinct level scoring 3 points
2. **Two SpO2 scales**: Scale 1 (standard) and Scale 2 (for patients with hypercapnic respiratory failure who have a lower target SpO2 range of 88-92%)
3. SpO2 Scale 2 must be explicitly ordered by a senior clinician and documented

## References
- Royal College of Physicians. National Early Warning Score (NEWS) 2: Standardising the assessment of acute-illness severity in the NHS. London: RCP, 2017.
- RCP London. NEWS2 and its role in patient safety: https://www.rcplondon.ac.uk/projects/outputs/national-early-warning-score-news-2

## How to Run
bash
python "National Early Warning Score (NEWS) 2/scripts/main.py" --patient_id <PATIENT_ID>
