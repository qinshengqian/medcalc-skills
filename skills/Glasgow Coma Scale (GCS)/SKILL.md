---
name: Glasgow Coma Scale (GCS)
description: Assesses level of consciousness in trauma and neurological patients based on eye opening, verbal, and motor responses
inputs:
  - name: patient_id
    type: string
    description: Patient ID to look up in the EHR database
outputs:
  - name: gcs_score
    type: integer
    description: Total Glasgow Coma Scale score (3-15)
  - name: eye_score
    type: integer
    description: Eye opening component score (1-4)
  - name: verbal_score
    type: integer
    description: Verbal response component score (1-5)
  - name: motor_score
    type: integer
    description: Motor response component score (1-6)
  - name: severity
    type: string
    description: Classification of TBI severity (mild/moderate/severe)
---

# Glasgow Coma Scale (GCS)

## Description
The Glasgow Coma Scale (GCS) is a clinical scale used to reliably and objectively assess and document a patient's level of consciousness. It is widely used in trauma and emergency settings to evaluate neurological status, guide clinical decision-making, and track changes over time.

## Clinical Use Case
- Initial assessment of trauma patients to establish baseline neurological status
- Serial monitoring of patients with head injuries or altered consciousness
- Determining severity of traumatic brain injury (TBI)
- Guiding decisions about imaging, intubation, and surgical intervention
- Assessing reliability of clinical examination for spine clearance

## Calculation Steps

### Step 1: Assess Eye Opening Response (E)
- **4** = Spontaneous (eyes open with blinking at baseline)
- **3** = To voice/speech (opens eyes to verbal stimulus)
- **2** = To pain (opens eyes only to painful stimulus)
- **1** = None (no eye opening to any stimulus)

### Step 2: Assess Verbal Response (V)
- **5** = Oriented (patient knows who they are, where they are, and the time — full orientation to person, place, and time; e.g., 'oriented x3', 'oriented to person, place, and time')
- **4** = Confused (patient responds with words but is disoriented/confused; includes partial orientation with errors, confused speech, or orientation to only person/place without time)
- **3** = Inappropriate words (random or exclamatory speech, no sustained conversation)
- **2** = Incomprehensible sounds (moaning, groaning, no words)
- **1** = None (no verbal response)
- **1T** = Intubated (patient has endotracheal tube/tracheostomy; cannot assess verbal response. Scored as 1 with 'T' notation. The numerical total uses 1, but the T suffix indicates this is an artifact of intubation, not a true neurological deficit.)

### Step 3: Assess Motor Response (M)
- **6** = Obeys commands (patient moves as instructed)
- **5** = Localizes pain (purposeful movement toward painful stimulus)
- **4** = Withdrawal (pulls away from pain)
- **3** = Abnormal flexion (decorticate posturing)
- **2** = Extension (decerebrate posturing)
- **1** = None (no motor response)

### Step 4: Calculate Total GCS
**GCS = E + V + M** (range 3-15)

### Step 5: Classify Severity
- **Mild TBI**: GCS 13-15
- **Moderate TBI**: GCS 9-12
- **Severe TBI**: GCS 3-8

## Data Sources
The script searches the following EHR tables for GCS-related information:
1. **admission_record** - physical_examination and intact_physical_examination fields
2. **examination_report** - medical_history, exam_findings, exam_conclusion, intact_exam_report fields (for explicit GCS scores and component descriptions)
3. **diagnostic_record** - diagnosis_name field
4. **vital_signs** - systolic_pressure, heart_rate, breathe (for clinical context)

The script first attempts to extract explicit GCS component notation (e.g., "E3 V4 M6", "E=3 V=4 M=6") from documentation. If explicit components are not found, it falls back to keyword-based component scoring, and finally to extracting explicit total GCS scores (e.g., "GCS 13", "Initial GCS 13").

### Negation Detection
The script includes robust negation detection to avoid scoring negated findings:
- Patterns like "not", "does not", "no", "unresponsive", "unable to", "cannot", "fails to" preceding a keyword within the same clause
- Clause boundaries (semicolons, periods, colons) prevent cross-clause negation
- Example: "Unresponsive to voice" correctly negates E=3 (To voice)

### Clinical Inference
- **Non-intubated patients**: Eye opening is inferred from motor and verbal responses when not explicitly documented (e.g., M=6 and V≥4 → E=4)
- **Intubated patients**: Eye opening is inferred from motor response if not contradicted by documented negations (e.g., M=5 without negated eye levels → E=3)
- **Fallback**: When higher eye opening levels are explicitly negated and eye opening to pain is not documented, E=1 is assigned with a clinical note
- **False positive filtering**: Prevents radiologic terms (e.g., "intraventricular extension") from triggering motor response matches, and respiratory terms (e.g., "spontaneous breathing") from triggering eye opening matches

## Interpretation
- A GCS of 15 indicates a fully alert and oriented patient
- A GCS of 13-15 with any abnormal component warrants close monitoring
- A GCS ≤ 8 typically indicates need for airway protection/intubation
- In trauma, patients with GCS < 15 may not be reliable for clinical spine clearance
- Serial GCS assessments are critical; any decline of ≥ 2 points warrants urgent reassessment
- **Intubated patients**: Verbal response is scored as 1T. The numerical GCS total will be artificially low because the verbal component defaults to 1. The 'T' suffix indicates the low verbal score is due to intubation, not neurological impairment. Document pre-intubation GCS if available for accurate baseline assessment.

## How to Run
bash
python Glasgow\ Coma\ Scale\ \(GCS\)/scripts/main.py --patient_id <PATIENT_ID>


## References
- Teasdale G, Jennett B. Assessment of coma and impaired consciousness. Lancet. 1974;2(7872):81-84.
- MDCalc Glasgow Coma Scale: https://www.mdcalc.com/glasgow-coma-scale-score-gcs
