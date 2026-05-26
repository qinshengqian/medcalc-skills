---
name: FOUR (Full Outline of UnResponsiveness) Score
description: A comprehensive coma assessment scale that evaluates eye response, motor response, brainstem reflexes, and respiration pattern, providing a more complete neurological assessment than GCS, especially for intubated patients.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: eye_response_score
    type: integer
    description: Eye response component score (0-4)
  - name: motor_response_score
    type: integer
    description: Motor response component score (0-4)
  - name: brainstem_reflexes_score
    type: integer
    description: Brainstem reflexes component score (0-4)
  - name: respiration_score
    type: integer
    description: Respiration pattern component score (0-4)
  - name: total_four_score
    type: integer
    description: Total FOUR Score (0-16, lower = worse)
  - name: severity_category
    type: string
    description: Clinical severity classification based on total score
---

# FOUR (Full Outline of UnResponsiveness) Score

## Description
The FOUR (Full Outline of UnResponsiveness) Score is a validated coma assessment tool developed by Wijdicks et al. (2005) that overcomes key limitations of the Glasgow Coma Scale (GCS). It comprises four assessable components — Eye Response, Motor Response, Brainstem Reflexes, and Respiration — each scored from 0 to 4, yielding a total range of 0–16 (lower scores indicate worse neurological status).

## Clinical Use Case
The FOUR Score is particularly valuable when:
- The patient is intubated and verbal response cannot be assessed (unlike GCS which loses a third of its scoring range)
- Brainstem function needs to be explicitly evaluated (e.g., concern for herniation, uncal syndrome)
- Respiratory drive pattern provides critical prognostic information
- A more granular assessment of severe coma is needed (the GCS motor scale clusters severe injury states, while FOUR distinguishes brainstem reflex integrity)

## Calculation Steps

### 1. Eye Response (E)
- **4**: Eyelids open or opened, tracking, or blinking to command
- **3**: Eyelids open but not tracking
- **2**: Eyelids closed but open to loud voice
- **1**: Eyelids closed but open to pain
- **0**: Eyelids remain closed with pain

### 2. Motor Response (M)
- **4**: Thumbs-up, fist, or peace sign (hand gestures to command)
- **3**: Localizing to pain
- **2**: Flexion response to pain
- **1**: Extension response to pain
- **0**: No response to pain or generalized myoclonus status

### 3. Brainstem Reflexes (B)
- **4**: Pupil and corneal reflexes present
- **3**: One pupil wide and fixed (anisocoria with one nonreactive pupil)
- **2**: Pupil or corneal reflexes absent
- **1**: Pupil and corneal reflexes absent
- **0**: Absent pupil, corneal, and cough reflex

### 4. Respiration (R)
- **4**: Not intubated, regular breathing pattern
- **3**: Not intubated, Cheyne-Stokes breathing pattern
- **2**: Not intubated, irregular breathing
- **1**: Breathes above ventilator rate (spontaneous breathing present)
- **0**: Breathes at ventilator rate or apnea

### Total Score = E + M + B + R (range 0–16)

## Interpretation

| FOUR Score | Severity | Clinical Implication |
|-----------|----------|---------------------|
| 16        | Normal   | Full consciousness, all reflexes intact |
| 12–15     | Mild     | Mild neurological impairment |
| 8–11      | Moderate | Moderate coma; significant neurological dysfunction |
| 4–7       | Severe   | Severe coma; high mortality risk; brainstem involvement likely |
| 0–3       | Very Severe | Deep coma; imminent risk of brain death; maximal neurological failure |

### Key Prognostic Indicators Within Components:
- **Brainstem score ≤2**: Indicates significant brainstem dysfunction; correlates with herniation risk
- **Motor score ≤1**: Extension or no response portends poor outcome
- **Respiration score 0**: Absence of spontaneous respiratory drive signals severe brainstem failure
- **Anisocoria (B=3)**: Suggests uncal herniation compressing CN III; neurosurgical emergency

## References
1. Wijdicks EFM, Bamlet WR, Maramattom BV, Manno EM, McClelland RL. Validation of a new coma scale: The FOUR score. Ann Neurol. 2005;58(4):585-593.
2. Wijdicks EFM. The Comatose Patient. 2nd ed. Oxford University Press; 2014.
3. Iyer VN, Mandrekar JN, Danielson GD, et al. Validity of the FOUR score coma scale in the medical intensive care unit. Mayo Clin Proc. 2009;84(8):694-701.

## How to Run

bash
python "FOUR Full Outline of UnResponsiveness Score/scripts/main.py" --patient_id <PATIENT_ID>
