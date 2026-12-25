---
name: Disability Rating Scale (DRS)
description: A functional assessment measure for individuals with moderate and severe traumatic brain injury (TBI) that tracks recovery from coma to community across 8 items addressing impairment, disability, and handicap.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: drs_eye_opening
    type: integer
    description: Eye opening subscore (0-3)
  - name: drs_communication
    type: integer
    description: Communication ability subscore (0-4)
  - name: drs_motor_response
    type: integer
    description: Motor response subscore (0-5)
  - name: drs_feeding
    type: integer
    description: Feeding cognitive ability subscore (0-3)
  - name: drs_toileting
    type: integer
    description: Toileting cognitive ability subscore (0-3)
  - name: drs_grooming
    type: integer
    description: Grooming cognitive ability subscore (0-3)
  - name: drs_level_of_functioning
    type: integer
    description: Level of functioning subscore (0-5)
  - name: drs_employability
    type: integer
    description: Employability subscore (0-3)
  - name: drs_total
    type: integer
    description: Total DRS score (0-29)
  - name: drs_category
    type: string
    description: Disability category based on total score
---

# Disability Rating Scale (DRS)

## Description
The Disability Rating Scale (DRS) was developed by Rappaport et al. (1982) as a functional assessment measure for individuals with moderate and severe traumatic brain injury (TBI). It has 8 items that address the three original World Health Organization categories of impairment, disability, and handicap. The DRS can track an individual from coma to community.

## Clinical Use Case
The DRS is used to:
- Quantify disability in TBI patients from acute injury through rehabilitation
- Track functional changes over the course of recovery
- Guide rehabilitation planning and discharge disposition
- Inform prognostic discussions with families
- Serve as an outcome measure in TBI research

## Calculation Steps

### Item 1: Eye Opening (0-3)
- 0 = Spontaneous (eyes open with sleep/wake rhythms)
- 1 = To speech and/or sensory stimulation
- 2 = To pain
- 3 = None

### Item 2: Communication Ability (0-4)
- 0 = Oriented
- 1 = Confused
- 2 = Inappropriate
- 3 = Incomprehensible
- 4 = None

### Item 3: Motor Response (0-5)
- 0 = Obeys commands
- 1 = Localizes pain
- 2 = Flexion withdrawal
- 3 = Flexion posturing (decorticate)
- 4 = Extension posturing (decerebrate)
- 5 = None

### Item 4: Feeding - Cognitive Ability ONLY (0-3)
- 0 = Independent
- 1 = Requires supervision
- 2 = Requires assistance
- 3 = Dependent

### Item 5: Toileting - Cognitive Ability ONLY (0-3)
- 0 = Independent
- 1 = Requires supervision
- 2 = Requires assistance
- 3 = Dependent

### Item 6: Grooming - Cognitive Ability ONLY (0-3)
- 0 = Independent
- 1 = Requires supervision
- 2 = Requires assistance
- 3 = Dependent

### Item 7: Level of Functioning (0-5)
- 0 = Completely independent
- 1 = Independent in specialized environment
- 2 = Semi-independent (requires supervision)
- 3 = Mildly dependent (requires assistance)
- 4 = Moderately dependent (requires assistance with several activities)
- 5 = Extremely dependent (requires assistance with all activities)

### Item 8: Employability (0-3)
- 0 = Not restricted
- 1 = Part-time/sheltered work
- 2 = Sheltered workshop only
- 3 = Not employable

### Total Score = Sum of all 8 items (range 0-29)

## Interpretation

| DRS Score | Category |
|-----------|----------|
| 0 | No disability |
| 1 | Mild disability |
| 2-3 | Partial disability |
| 4-6 | Moderate disability |
| 7-11 | Moderately severe disability |
| 12-16 | Severe disability |
| 17-21 | Vegetative state |
| 22-29 | Extreme vegetative state |

**Important Note:** The DRS rating must be obtained while the individual is not under the influence of anesthesia, other mind-altering drugs, recent seizure, or recovering from surgical anesthesia.

## References
- Rappaport M, Hall KM, Hopkins K, Belleza T, Cope DN. Disability Rating Scale for severe head trauma: coma to community. Arch Phys Med Rehabil. 1982;63(3):118-123.
- Wright J. The Disability Rating Scale. The Center for Outcome Measurement in Brain Injury. 2000.
- https://www.tbims.org/combi/drs/

## How to Run

python "Disability Rating Scale (DRS)/scripts/main.py" --patient_id <PATIENT_ID>
