---
name: FOUR (Full Outline of UnResponsiveness) Score
description: A coma scale that evaluates eye response, motor response, brainstem reflexes, and respiration pattern, designed to overcome GCS limitations especially in intubated patients.
inputs:
  - name: eye_response
    type: integer
    description: Eye response score (0-4). 4=tracking/blinking to command, 3=open but not tracking, 2=open to loud voice, 1=open to pain, 0=no eye opening to pain.
  - name: motor_response
    type: integer
    description: Motor response score (0-4). 4=thumbs-up/fist/peace sign, 3=localizing to pain, 2=flexion to pain, 1=extension to pain, 0=no response or myoclonus.
  - name: brainstem_reflexes
    type: integer
    description: Brainstem reflex score (0-4). 4=pupil and corneal reflexes present, 3=one pupil wide and fixed, 2=pupil OR corneal reflex absent, 1=pupil AND corneal reflexes absent, 0=all absent including cough.
  - name: respiration
    type: integer
    description: Respiration score (0-4). 4=not intubated regular pattern, 3=not intubated Cheyne-Stokes, 2=not intubated irregular, 1=breathes above ventilator rate, 0=breathes at ventilator rate or apnea.
outputs:
  - name: four_score_total
    type: integer
    description: Total FOUR Score (0-16), where lower scores indicate deeper coma.
  - name: eye_response_score
    type: integer
    description: Individual eye response component score (0-4).
  - name: motor_response_score
    type: integer
    description: Individual motor response component score (0-4).
  - name: brainstem_reflex_score
    type: integer
    description: Individual brainstem reflex component score (0-4).
  - name: respiration_score
    type: integer
    description: Individual respiration component score (0-4).
  - name: interpretation
    type: string
    description: Clinical interpretation of the FOUR Score result.
---

# FOUR (Full Outline of UnResponsiveness) Score

## Description
The FOUR Score is a validated coma assessment scale developed to address the limitations of the Glasgow Coma Scale (GCS), particularly in intubated patients. It evaluates four domains: Eye Response, Motor Response, Brainstem Reflexes, and Respiration pattern, each scored from 0 to 4, yielding a total score range of 0-16.

## Clinical Use Case
The FOUR Score is especially useful when:
- The patient is intubated and cannot be verbally assessed (eliminates the GCS verbal component problem)
- Brainstem function assessment is needed (not captured by GCS)
- Respiratory drive pattern needs to be documented (not captured by GCS)
- A more granular assessment of consciousness is needed in the Neuro ICU
- The clinician needs to detect early signs of herniation (pupil findings are built into the score)

## Calculation Steps

### Eye Response (E): 0-4
- **4**: Eyelids open or opened, tracking, or blinking to command
- **3**: Eyelids open but not tracking
- **2**: Eyelids closed but open to loud voice
- **1**: Eyelids closed but open to pain
- **0**: Eyelids remain closed with pain

### Motor Response (M): 0-4
- **4**: Thumbs-up, fist, or peace sign to command
- **3**: Localizing to pain
- **2**: Flexion response to pain (decorticate)
- **1**: Extension response to pain (decerebrate)
- **0**: No response to pain or generalized myoclonus status

### Brainstem Reflexes (B): 0-4
- **4**: Pupil and corneal reflexes present
- **3**: One pupil wide and fixed
- **2**: Pupil OR corneal reflexes absent
- **1**: Pupil AND corneal reflexes absent
- **0**: Absent pupil, corneal, and cough reflex

### Respiration (R): 0-4
- **4**: Not intubated, regular breathing pattern
- **3**: Not intubated, Cheyne-Stokes breathing pattern
- **2**: Not intubated, irregular breathing pattern
- **1**: Breathes above ventilator rate
- **0**: Breathes at ventilator rate or apnea

### Total FOUR Score = E + M + B + R (range 0-16)

## Interpretation
- **16**: Normal consciousness, full responsiveness
- **12-15**: Mild impairment, good prognosis
- **8-11**: Moderate impairment, variable prognosis
- **4-7**: Severe impairment, poor prognosis
- **0-3**: Deep coma or brain death scenario, very poor prognosis

A FOUR Score ≤4 may indicate potential brain death, especially if individual component scores are all 0-1. The brainstem reflex component is critical for detecting herniation - a score of 3 (one fixed pupil) should prompt immediate neurosurgical intervention. The respiration component provides information not available in GCS about the patient's ventilatory drive.

## References
1. Wijdicks EFM, Bamlet WR, Maramattom BV, Manno EM, McClelland RL. Validation of a new coma scale: The FOUR score. Ann Neurol. 2005;58(4):585-593.
2. Wijdicks EFM. The Comatose Patient. 2nd ed. Oxford University Press; 2014.
3. Kevric M, et al. FOUR Score vs GCS: A Systematic Review. Neurocrit Care. 2020.

## How to Run
bash
python "FOUR Score/scripts/main.py" --patient_id <PATIENT_ID>
