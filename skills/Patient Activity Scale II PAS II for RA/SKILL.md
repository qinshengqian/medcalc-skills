---
name: Patient Activity Scale II (PAS II) for RA
description: Quantifies severity of rheumatoid arthritis (RA) using patient-reported symptoms including HAQ-II disability index, pain VAS, and patient global assessment.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: haq_ii
    type: float
    description: Health Assessment Questionnaire Disability Index II score (0-3), calculated as mean of 10 functional item scores
  - name: pain_vas
    type: float
    description: Pain Visual Analog Scale score (0-10)
  - name: ptga
    type: float
    description: Patient Global Assessment of disease activity score (0-10)
  - name: pas_ii
    type: float
    description: Patient Activity Scale II score (0-10), calculated as (Pain + PtGA + HAQ-II*3.33) / 3
  - name: disease_activity
    type: string
    description: Disease activity category based on PAS II score (Remission <1.9, Low 1.9-3.2, Moderate 3.3-5.3, High >5.3)
---

# Patient Activity Scale II (PAS II) for RA

## Description
The Patient Activity Scale II (PAS II) is a validated, patient-reported composite measure that quantifies disease severity in rheumatoid arthritis. It combines three components into a single 0-10 score:
1. **Pain Visual Analog Scale (VAS)**: Patient-rated pain on a 0-10 scale
2. **Patient Global Assessment (PtGA)**: Patient-rated overall disease impact on a 0-10 scale
3. **Health Assessment Questionnaire Disability Index II (HAQ-II)**: A 10-item functional disability questionnaire scored 0-3

## Clinical Use Case
The PAS II is used in routine RA clinical practice to:
- Establish baseline symptom burden from the patient's perspective
- Track treatment response over time
- Support shared decision-making around treatment goals
- Satisfy quality measure requirements for periodic RA disease activity assessment

It is an alternative to the original PAS with fewer questions but equivalent accuracy.

## Calculation Steps

### Step 1: Compute HAQ-II
The HAQ-II consists of 10 functional items, each scored:
- Without any difficulty = 0
- With some difficulty = 1
- With much difficulty = 2
- Unable = 3

HAQ-II = mean of all 10 item scores (range 0-3)

The 10 items are:
1. Stand up from a straight chair
2. Walk outdoors on flat ground
3. Get on and off the toilet
4. Reach and get down a 5-pound object from just above the head
5. Open car doors
6. Do outside work (such as yard work)
7. Wait in a line for 15 minutes
8. Lift heavy objects
9. Move heavy objects
10. Go up 2 or more flights of stairs

### Step 2: Retrieve Patient-Reported Scores
- Pain VAS: 0-10 scale (10 = worst pain imaginable)
- PtGA: 0-10 scale (10 = worst possible health)

### Step 3: Calculate PAS II
**PAS II = (Pain VAS + PtGA + HAQ-II × 3.33) / 3**

Range: 0 to ~10

### Step 4: Interpret Disease Activity
| PAS II Score | Disease Activity Category |
|--------------|--------------------------|
| < 1.9        | Remission               |
| 1.9 – 3.2    | Low                     |
| 3.3 – 5.3    | Moderate                |
| > 5.3        | High                    |

## Interpretation
- A PAS II score >5.3 indicates high disease activity, suggesting the need for treatment escalation.
- Moderate activity (3.3-5.3) warrants consideration of therapy adjustment.
- Low activity or remission suggests adequate disease control.
- Results should be interpreted alongside clinical findings and laboratory data.

## References
1. Wolfe F, Michaud K, Pincus T. A composite disease activity scale for clinical practice, observational studies and clinical trials: the Patient Activity Scale (PAS/PAS-II). J Rheumatol. 2005;32(12):2410-2415.
2. Parekh K, Mjugwira M, Michaud K, et al. The patient activity scale-II is a generic indicator of active disease across different rheumatic disorders. J Clin Rheumatol. 2010;16(7):327-331.

## How to Run
bash
python "Patient Activity Scale II PAS II for RA/scripts/main.py" --patient_id <PATIENT_ID>
