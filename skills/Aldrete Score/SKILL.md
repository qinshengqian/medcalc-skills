---
name: Aldrete Score
description: Post-anesthetic recovery scoring system to assess PACU discharge readiness across 5 domains: activity, respiration, circulation, consciousness, and oxygen saturation.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve EHR data
outputs:
  - name: activity_score
    type: integer
    description: Score for motor activity (0-2)
  - name: respiration_score
    type: integer
    description: Score for respiratory function (0-2)
  - name: circulation_score
    type: integer
    description: Score for circulatory stability (0-2)
  - name: consciousness_score
    type: integer
    description: Score for level of consciousness (0-2)
  - name: oxygen_saturation_score
    type: integer
    description: Score for oxygenation status (0-2)
  - name: total_score
    type: integer
    description: Sum of all 5 domain scores (0-10)
  - name: discharge_ready
    type: boolean
    description: Whether the patient meets the PACU discharge threshold (score >= 9)
---

# Aldrete Score

## Description
The Aldrete Score (also known as the Post-Anesthetic Recovery Score or PAR Score) is a widely used clinical assessment tool to evaluate a patient's readiness for discharge from the Post-Anesthesia Care Unit (PACU). It was developed by Dr. Jorge Aldrete and assesses recovery across five physiological domains.

## Clinical Use Case
This calculator is used in the PACU setting to systematically evaluate post-anesthesia recovery and determine if a patient meets standardized discharge criteria. A score of 9 or greater (out of 10) generally indicates readiness for discharge.

## Calculation Steps

### 1. Activity (Motor Function)
- **2 points**: Able to move all four extremities voluntarily or on command
- **1 point**: Able to move two extremities
- **0 points**: Unable to move any extremity

### 2. Respiration
- **2 points**: Able to breathe deeply and cough freely
- **1 point**: Dyspnea, shallow breathing, or limited breathing
- **0 points**: Apneic

### 3. Circulation (Blood Pressure)
- **2 points**: BP within ±20% of pre-anesthetic baseline
- **1 point**: BP within ±20-50% of pre-anesthetic baseline
- **0 points**: BP beyond ±50% of pre-anesthetic baseline

### 4. Consciousness
- **2 points**: Fully awake
- **1 point**: Arousable on calling
- **0 points**: Not responding

### 5. Oxygen Saturation
- **2 points**: SpO2 > 92% on room air
- **1 point**: Needs supplemental O2 to maintain SpO2 > 90%
- **0 points**: SpO2 < 90% even with supplemental O2

### Total Score
Sum all five domain scores. Maximum = 10. Minimum = 0.

## Interpretation
- **Score 9-10**: Patient meets standard PACU discharge criteria
- **Score 7-8**: Patient requires continued monitoring; may need intervention
- **Score < 7**: Patient is not ready for discharge; clinical intervention likely needed

## How to Run
bash
python Aldrete\ Score/scripts/main.py --patient_id <PATIENT_ID>


## References
- Aldrete JA, Kroulik D. A postanesthetic recovery score. Anesth Analg. 1970;49(6):924-934.
- Aldrete JA. The post-anesthesia recovery score revisited. J Clin Anesth. 1995;7(1):89-91.