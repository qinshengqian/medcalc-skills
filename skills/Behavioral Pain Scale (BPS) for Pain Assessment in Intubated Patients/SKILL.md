---
name: Behavioral Pain Scale (BPS) for Pain Assessment in Intubated Patients
description: Assesses pain intensity in intubated, non-communicative ICU patients using three behavioral domains: facial expression, upper limb movement, and compliance with mechanical ventilation.
inputs:
  - name: facial_expression
    type: integer
    description: 'Facial expression score (1=Relaxed, 2=Partially tightened e.g. brow lowering, 3=Fully tightened e.g. eyelid closing, 4=Grimacing)'
  - name: upper_limbs
    type: integer
    description: 'Upper limb movement score (1=No movement, 2=Partial bending includes finger movements, 3=Fully bent with finger flexion, 4=Permanently retracted)'
  - name: compliance_ventilation
    type: integer
    description: 'Compliance with ventilation score (1=Tolerating movement, 2=Coughing but tolerating ventilation most of the time, 3=Fighting ventilator, 4=Unable to control ventilation)'
outputs:
  - name: bps_score
    type: integer
    description: 'Total BPS score ranging from 3 (no pain) to 12 (maximum pain). Score >=5 suggests significant pain requiring intervention.'
---

# Behavioral Pain Scale (BPS) for Pain Assessment in Intubated Patients

## Description
The Behavioral Pain Scale (BPS) is a validated, observer-based pain assessment tool designed for use in intubated and mechanically ventilated patients who cannot self-report pain. It evaluates three behavioral domains that are indicative of pain in this population.

## Clinical Use Case
The BPS is used in ICU settings for patients who are intubated and unable to communicate their pain level. It is particularly valuable during:
- Procedural pain assessment (e.g., suctioning, turning, wound care)
- Resting pain assessment between procedures
- Guiding analgesic titration and sedation management
- Monitoring pain during sedation weaning protocols

## Calculation Steps
The BPS evaluates three domains, each scored from 1 to 4:

### Domain 1: Facial Expression
| Score | Description |
|-------|-------------|
| 1 | Relaxed |
| 2 | Partially tightened (e.g., brow lowering) |
| 3 | Fully tightened (e.g., eyelid closing) |
| 4 | Grimacing |

### Domain 2: Upper Limbs
| Score | Description |
|-------|-------------|
| 1 | No movement |
| 2 | Partial bending (includes finger movements) |
| 3 | Fully bent with finger flexion |
| 4 | Permanently retracted |

### Domain 3: Compliance with Ventilation
| Score | Description |
|-------|-------------|
| 1 | Tolerating movement |
| 2 | Coughing but tolerating ventilation for most of the time |
| 3 | Fighting ventilator |
| 4 | Unable to control ventilation |

**Total BPS Score** = Sum of all three domain scores (range: 3-12)

## Interpretation
| Score Range | Interpretation |
|-------------|---------------|
| 3 | No pain indicators |
| 4-5 | Mild pain; consider non-pharmacologic interventions and monitoring |
| 6-8 | Moderate pain; analgesic intervention recommended |
| 9-12 | Severe pain; urgent analgesic intervention required |

A BPS score ≥5 is generally considered to indicate clinically significant pain requiring assessment and potential intervention. A change of ≥2 points suggests a clinically meaningful change in pain status.

## References
- Payen JF, Bru O, Bosson JL, et al. Assessing pain in critically ill sedated patients by using a behavioral pain scale. Crit Care Med. 2001;29(12):2258-2263.
- Aissaoui Y, Zeggwagh AA, Zekraoui A, Abidi K, Abouqal R. Validation of a behavioral pain scale in critically ill, sedated, and mechanically ventilated patients. Crit Care Med. 2005;33(5):1051-1055.

## How to Run
bash
python "Behavioral Pain Scale (BPS) for Pain Assessment in Intubated Patients/scripts/main.py" --patient_id <PATIENT_ID>

The script will query the EHR database for the patient's vital signs, clinical notes, and behavioral observations, then calculate the BPS score based on documented behavioral indicators during noxious procedures and at rest.