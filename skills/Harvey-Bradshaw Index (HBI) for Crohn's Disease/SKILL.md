---
name: Harvey-Bradshaw Index (HBI) for Crohn's Disease
description: Calculates the Harvey-Bradshaw Index to assess Crohn's disease activity based on clinical symptoms, physical examination findings, and complications.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve clinical data from the EHR database.
outputs:
  - name: hbi_score
    type: integer
    description: The total Harvey-Bradshaw Index score (0+).
  - name: disease_activity
    type: string
    description: Classification of disease activity (Remission, Mild, Moderate, Severe).
  - name: component_breakdown
    type: object
    description: Detailed breakdown of each HBI component score.
---

# Harvey-Bradshaw Index (HBI) for Crohn's Disease

## Description
The Harvey-Bradshaw Index (HBI) is a simplified clinical index for assessing Crohn's disease activity. It is a non-invasive modification of the Crohn's Disease Activity Index (CDAI) that relies on clinical parameters readily available at the bedside without requiring a 7-day diary.

## Clinical Use Case
Used to objectively measure and track Crohn's disease activity in clinical practice and research. Helps guide therapeutic decisions regarding escalation or de-escalation of treatment.

## Calculation Steps
The HBI consists of 5 components:

1. **General Well-being** (0-4):
   - 0 = Very well
   - 1 = Slightly below par
   - 2 = Poor
   - 3 = Very poor
   - 4 = Terrible

2. **Abdominal Pain** (0-3):
   - 0 = None
   - 1 = Mild
   - 2 = Moderate
   - 3 = Severe

3. **Number of Liquid Stools per Day** (score = number of liquid stools): Count of liquid/watery stools per day.

4. **Abdominal Mass** (0-3):
   - 0 = None
   - 1 = Dubious
   - 2 = Definite
   - 3 = Definite and tender

5. **Complications** (each scores 1 point, sum all):
   - Arthralgia
   - Uveitis
   - Erythema nodosum
   - Aphthous ulcers
   - Pyoderma gangrenosum
   - Anal fissure
   - New fistula
   - Abscess
   - Other complication related to Crohn's disease (e.g., fever requiring treatment)

**Total HBI = Sum of all 5 components**

## Interpretation
- **0-4**: Remission (asymptomatic)
- **5-7**: Mild disease
- **8-16**: Moderate disease
- **>16**: Severe disease

## How to Run
bash
python "Harvey-Bradshaw Index (HBI) for Crohn's Disease/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Harvey RF, Bradshaw JM. A simple index of Crohn's-disease activity. Lancet. 1980;1(8167):514.
- Vermeire S, et al. Validation of the Harvey-Bradshaw Index for Crohn's disease. Inflamm Bowel Dis. 2010;16(4):637-643.
