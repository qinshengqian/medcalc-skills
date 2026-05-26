---
name: Nonverbal Pain Scale (NVPS) for Nonverbal Patients
description: Quantifies pain in patients unable to speak (due to intubation, dementia, cognitive impairment, etc.) using behavioral and physiological indicators.
inputs:
  - name: patient_id
    type: string
    description: The unique identifier for the patient in the EHR database.
outputs:
  - name: face_score
    type: integer
    description: Score for facial expression (0-2)
  - name: activity_score
    type: integer
    description: Score for body movement/activity (0-2)
  - name: guarding_score
    type: integer
    description: Score for guarding behavior (0-2)
  - name: physiology_score
    type: integer
    description: Score for vital sign changes (0-2)
  - name: respiratory_score
    type: integer
    description: Score for respiratory indicators (0-2)
  - name: total_nvps_score
    type: integer
    description: Total NVPS score (0-10)
  - name: interpretation
    type: string
    description: Pain severity interpretation based on total score
---

# Nonverbal Pain Scale (NVPS) for Nonverbal Patients

## Description
The Nonverbal Pain Scale (NVPS) is a validated behavioral pain assessment tool designed for patients who are unable to self-report pain. It was originally developed for use in adult burn trauma units and has since been widely adopted in critical care settings. The NVPS evaluates pain through five domains: facial expression, activity/movement, guarding, physiological indicators (vital signs), and respiratory compliance.

## Clinical Use Case
The NVPS is appropriate for:
- Intubated or mechanically ventilated patients
- Patients with dementia or major neurocognitive disorder
- Patients with cognitive impairment who cannot reliably self-report
- Postoperative patients with altered consciousness
- Any nonverbal patient where self-report of pain is not obtainable

This tool is particularly useful for patients who have been extubated but remain nonverbal due to cognitive baseline, as it captures both behavioral and autonomic signs of pain.

## Calculation Steps

### Domain 1: Face
- **0**: No particular expression or smile
- **1**: Occasional grimace, tearing, frowning, wrinkled forehead
- **2**: Frequent grimace, tearing, frowning, wrinkled forehead

### Domain 2: Activity (movement)
- **0**: Lying quietly, normal position
- **1**: Seeking attention through movement or slow, cautious movement
- **2**: Restless, excessive activity and/or withdrawal reflexes

### Domain 3: Guarding
- **0**: Lying quietly, no positioning of hands over areas of the body
- **1**: Splinting areas of the body, tense
- **2**: Rigid, stiff

### Domain 4: Physiology (vital signs)
- **0**: Baseline vital signs unchanged
- **1**: Change in SBP >20 mmHg or HR >20 bpm
- **2**: Change in SBP >30 mmHg or HR >25 bpm

### Domain 5: Respiratory
- **0**: Baseline RR/SpO₂ synchronous with ventilator
- **1**: RR >10 bpm over baseline, 5% decrease SpO₂ or mild ventilator asynchrony
- **2**: RR >20 bpm over baseline, 10% decrease SpO₂ or severe ventilator asynchrony

### Total Score
Sum all five domain scores. Range: 0–10.

## Interpretation
- **0**: No pain
- **1–2**: Minimal/mild pain
- **3–6**: Moderate pain
- **7–10**: Severe pain

Scores >2 indicate unacceptable pain requiring analgesic intervention and reassessment.

## References
- Odhner M, Wegman D, Freeland N, Stein S, Ingersoll G. Development and testing of the Nonverbal Pain Scale for adults. Medsurg Nursing. 2003;12(6):385-392.
- Wegman DA, Freeland NH, Stein S, Ingersoll GL. Tool for pain assessment. Critical Care Nurse. 2005;25(1):14-16.
- MDCalc: Nonverbal Pain Scale (NVPS) for Nonverbal Patients. https://www.mdcalc.com/calc/3621/nonverbal-pain-scale-nvps-nonverbal-patients

## How to Run
bash
python "Nonverbal Pain Scale (NVPS) for Nonverbal Patients/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's vital signs, nursing assessments, and clinical observations
2. Map clinical findings to each NVPS domain using keyword-based scoring
3. Calculate the total NVPS score and provide interpretation
4. Output a structured JSON result with individual domain scores and total score