---
name: Disability Rating Scale (DRS)
description: A functional assessment measure for individuals with moderate and severe traumatic brain injury (TBI) that tracks recovery from coma to community across 8 items addressing impairment, disability, and handicap.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: drs_eye_opening
    type: integer
    description: Eye opening subscore (0-3)
  - name: drs_communication
    type: integer
    description: Communication ability subscore (0-4)
  - name: drs_motor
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
  - name: drs_functioning
    type: integer
    description: Level of functioning subscore (0-5)
  - name: drs_employability
    type: integer
    description: Employability subscore (0-3)
  - name: drs_total
    type: integer
    description: Total DRS score (0-29)
---

# Disability Rating Scale (DRS)

## Description
The Disability Rating Scale (DRS) was developed by Rappaport et al. in 1977 as a functional assessment measure for individuals with moderate and severe traumatic brain injury (TBI). It has 8 items that address the three original World Health Organization categories of impairment, disability, and handicap. One key advantage of the DRS is its ability to track an individual from coma to community.

## Clinical Use Case
The DRS is used in inpatient rehabilitation settings for patients with moderate-to-severe TBI to:
- Quantify level of disability from coma through community reintegration
- Track functional changes over the course of recovery
- Guide rehabilitation planning and discharge disposition
- Inform prognostic discussions with families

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
- 0 = Independent (can plan and prepare meals)
- 1 = Requires supervision
- 2 = Requires assistance
- 3 = Dependent (cannot feed self even with assistance)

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
- 1 = Independent in modified environment
- 2 = Mildly dependent (requires limited assistance)
- 3 = Moderately dependent (requires moderate assistance)
- 4 = Markedly dependent (requires assistance for all activities)
- 5 = Extremely disabled (not conscious or totally dependent)

### Item 8: Employability (0-3)
- 0 = Not restricted (full-time worker/homemaker/student)
- 1 = Selected jobs (competitive, restricted)
- 2 = Sheltered workshop
- 3 = Not employable

### Total Score = Sum of all 8 items (0-29)

## Interpretation
| DRS Score | Category |
|-----------|----------|
| 0 | No disability |
| 1 | Mild |
| 2-3 | Partial |
| 4-6 | Moderate |
| 7-11 | Moderately severe |
| 12-16 | Severe |
| 17-21 | Extremely severe |
| 22-24 | Vegetative state |
| 25-29 | Extreme vegetative state |

**Important Note:** The DRS rating must be obtained while the individual is not under the influence of anesthesia, other mind-altering drugs, recent seizure, or recovering from surgical anesthesia. For acutely sedated patients, the DRS should be interpreted with caution and may underestimate true neurological recovery potential.

## References
1. Rappaport M, Hall KM, Hopkins K, Belleza T, Cope DN. Disability Rating Scale for severe head trauma: coma to community. Arch Phys Med Rehabil. 1982;63(3):118-123.
2. Wright J. The Disability Rating Scale. The Center for Outcome Measurement in Brain Injury. 2000.
3. Zasler ND, Katz DI, Zafonte RD. Brain Injury Medicine: Principles and Practice. Demos Medical Publishing.

## How to Run
bash
python "Disability Rating Scale/scripts/main.py" --patient_id <PATIENT_ID>
