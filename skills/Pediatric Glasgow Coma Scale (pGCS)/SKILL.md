---
name: Pediatric Glasgow Coma Scale (pGCS)
description: Assesses level of consciousness in pediatric patients based on age-adjusted eye opening, verbal, and motor responses
inputs:
  - name: patient_id
    type: string
    description: Patient ID to look up in the EHR database
outputs:
  - name: pgcs_score
    type: integer
    description: Total Pediatric Glasgow Coma Scale score (3-15)
  - name: eye_score
    type: integer
    description: Eye opening component score (1-4)
  - name: verbal_score
    type: integer
    description: Verbal response component score (1-5), age-adjusted
  - name: motor_score
    type: integer
    description: Motor response component score (1-6)
  - name: severity
    type: string
    description: Classification of TBI severity (mild/moderate/severe)
---

# Pediatric Glasgow Coma Scale (pGCS)

## Description
The Pediatric Glasgow Coma Scale (pGCS) is an age-adapted version of the standard GCS used to assess and document the level of consciousness in infants and children. It modifies the verbal response component based on the child's developmental stage, while the eye opening and motor response components remain the same as the adult GCS.

## Clinical Use Case
- Initial assessment of pediatric trauma patients to establish baseline neurological status
- Serial monitoring of children with head injuries or altered consciousness
- Determining severity of traumatic brain injury (TBI) in pediatric patients
- Guiding decisions about imaging, intubation, and surgical intervention
- Assessing need for airway protection in obtunded children

## Calculation Steps

### Step 1: Determine Patient Age Group
- **0-2 years**: Pre-verbal infant/toddler
- **2-5 years**: Developing language (toddler/preschool)
- **5+ years**: School-age/adolescent (same as adult GCS)

### Step 2: Assess Eye Opening Response (E) — Same for all ages
- **4** = Spontaneous (eyes open with blinking at baseline)
- **3** = To voice/speech (opens eyes to verbal stimulus)
- **2** = To pain (opens eyes only to painful stimulus)
- **1** = None (no eye opening to any stimulus)

### Step 3: Assess Verbal Response (V) — Age-adjusted

**Age 0-2 years (Pre-verbal):**
- **5** = Coos/babbles appropriately
- **4** = Irritable cry, consolable
- **3** = Cries persistently to pain
- **2** = Moans to pain
- **1** = No vocal response

**Age 2-5 years (Developing language):**
- **5** = Appropriate words/phrases
- **4** = Inappropriate words
- **3** = Cries and/or screams
- **2** = Grunts
- **1** = No vocal response

**Age 5+ years (School-age/Adolescent/Adult):**
- **5** = Oriented (person, place, time)
- **4** = Confused
- **3** = Inappropriate words
- **2** = Incomprehensible sounds (moaning, groaning)
- **1** = No verbal response

**Intubated patients:** V = 1T (cannot assess verbal response)

### Step 4: Assess Motor Response (M) — Same for all ages
- **6** = Obeys commands
- **5** = Localizes pain
- **4** = Withdrawal
- **3** = Abnormal flexion (decorticate posturing)
- **2** = Extension (decerebrate posturing)
- **1** = None (no motor response)

### Step 5: Calculate Total pGCS
**pGCS = E + V + M** (range 3-15)

### Step 6: Classify Severity
- **Mild TBI**: pGCS 13-15
- **Moderate TBI**: pGCS 9-12
- **Severe TBI**: pGCS 3-8

## Data Sources
The script searches the following EHR tables for pGCS-related information:
1. **patient_information** - birth_date for age calculation
2. **examination_report** - patient_age, patient_age_unit for age; medical_history, exam_findings, exam_conclusion, intact_exam_report fields for GCS components
3. **admission_record** - physical_examination and intact_physical_examination fields for neurological descriptions
4. **diagnostic_record** - diagnosis_name field for context
5. **vital_signs** - systolic_pressure, heart_rate, breathe for clinical context

The script uses age-appropriate verbal response scoring based on the patient's age group. It first attempts to extract explicit GCS component notation, then falls back to keyword-based scoring.

## Interpretation
- A pGCS of 15 indicates a fully alert and appropriately responsive child
- A pGCS ≤ 8 typically indicates need for airway protection/intubation
- In pediatric trauma, pGCS < 15 may not be reliable for clinical spine clearance
- Serial pGCS assessments are critical; any decline of ≥ 2 points warrants urgent reassessment
- For intubated patients, the verbal component is scored as 1T; document pre-intubation GCS if available
- Age-appropriate verbal scoring is essential to avoid under-scoring young children who cannot yet use words

## How to Run
bash
python Pediatric\ Glasgow\ Coma\ Scale\ \(pGCS\)/scripts/main.py --patient_id <PATIENT_ID>


## References
- James HE, et al. The Glasgow Coma Scale. In: Brain Insults in Infants and Children. 1985.
- Simpson D, Reilly P. Pediatric coma scale. Lancet. 1982;2(8295):450.
- MDCalc Pediatric Glasgow Coma Scale: https://www.mdcalc.com/pediatric-glasgow-coma-scale