---
name: APGAR Score
description: Calculates the APGAR score at 1 and 5 minutes after birth to assess newborn transition and need for resuscitation.
inputs:
  - name: patient_id
    type: string
    description: The patient ID to look up delivery room assessment data
outputs:
  - name: apgar_1min
    type: integer
    description: APGAR score at 1 minute (0-10)
  - name: apgar_5min
    type: integer
    description: APGAR score at 5 minutes (0-10)
  - name: interpretation
    type: string
    description: Clinical interpretation of the scores
---

# APGAR Score

## Description
The APGAR score is a rapid assessment tool used to evaluate the newborn's physical condition at 1 and 5 minutes after birth. It consists of five components, each scored 0, 1, or 2.

## Clinical Use Case
Used for every newborn delivery to assess how well the infant is transitioning to extrauterine life and to determine the need for resuscitative interventions.

## Calculation Steps
The APGAR acronym:
- **A**ppearance (Skin Color): 0 = blue/pale all over; 1 = acrocyanosis (blue extremities, pink body); 2 = completely pink
- **P**ulse (Heart Rate): 0 = absent; 1 = <100 bpm; 2 = ≥100 bpm
- **G**rimace (Reflex Irritability): 0 = no response; 1 = grimace/feeble cry; 2 = cough/sneeze/vigorous cry to stimulation
- **A**ctivity (Muscle Tone): 0 = limp/flaccid; 1 = some flexion; 2 = active motion/flexion
- **R**espiration (Respiratory Effort): 0 = absent; 1 = slow/irregular/weak cry; 2 = good cry/good breathing

Sum all five components for 1-minute and 5-minute scores.

## Interpretation
- **7-10**: Normal, vigorous infant
- **4-6**: Moderately depressed, may need stimulation/suctioning
- **0-3**: Severely depressed, requires immediate resuscitation

A 5-minute score <7 warrants continued monitoring and may indicate increased risk of neonatal morbidity.

## Data Sources
The calculator searches the following EHR tables for APGAR/delivery data:
1. `examination_report` - APGAR, delivery, newborn, or neonatal exam items
2. `admission_record` - Document content including delivery notes with APGAR scores
3. `diagnostic_record` - Liveborn/delivery diagnoses

It first attempts to extract explicit APGAR scores from clinical text, then falls back to parsing individual components.

## How to Run
bash
python "APGAR Score/scripts/main.py" --patient_id <PATIENT_ID>



## References
- Apgar, V. (1953). A proposal for a new method of evaluation of the newborn infant. Anesthesia & Analgesia, 32(4), 260-267.
- American Academy of Pediatrics, Committee on Fetus and Newborn. APGAR Score guidelines.