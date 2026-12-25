---
name: Morse Fall Scale
description: Assesses inpatient fall risk based on history of falling, secondary diagnoses, ambulatory aids, IV access, gait, and mental status.
inputs:
  - name: history_of_falling
    type: string
    description: "History of falling within the past 3 months: 'no' (0), 'yes' (25)"
  - name: secondary_diagnosis
    type: string
    description: "Presence of secondary diagnoses requiring treatment: 'no' (0), 'yes' (15)"
  - name: ambulatory_aid
    type: string
    description: "Use of ambulatory aid: 'none' (0), 'crutches/cane/walker' (15), 'furniture' (30)"
  - name: iv_access
    type: string
    description: "IV therapy or heparin lock: 'no' (0), 'yes' (20)"
  - name: gait
    type: string
    description: "Gait quality: 'normal' (0), 'weak' (10), 'impaired' (20)"
  - name: mental_status
    type: string
    description: "Mental status: 'oriented' (0), 'overestimates ability/forgetful' (15)"
outputs:
  - name: total_score
    type: integer
    description: "Total Morse Fall Scale score (0-125)"
  - name: risk_level
    type: string
    description: "Fall risk category: low (0-24), moderate (25-44), high (>=45)"
---

# Morse Fall Scale

## Description
The Morse Fall Scale (MFS) is a rapid and simple method of assessing a patient's likelihood of falling. It consists of six variables that are quick to score and have been shown to be significant predictors of patient falls.

## Clinical Use Case
Used in hospital and institutional settings to identify patients at risk for falls so that appropriate fall prevention interventions can be implemented. It is the most widely used fall risk assessment tool in acute care settings.

## Calculation Steps
The MFS assigns a numerical value to each of six risk factors:

1. **History of falling (within 3 months)**: No = 0, Yes = 25
2. **Secondary diagnosis**: No = 0, Yes = 15
3. **Ambulatory aid**: None/bed rest/nurse assist = 0, Crutches/cane/walker = 15, Furniture = 30
4. **IV/Heparin lock**: No = 0, Yes = 20
5. **Gait**: Normal/bed rest/wheelchair = 0, Weak = 10, Impaired = 20
6. **Mental status**: Oriented to own ability = 0, Overestimates/forgets limitations = 15

Total score = Sum of all item scores (range 0–125)

## Interpretation
- **0–24**: Low fall risk — No special precautions needed beyond standard safety measures
- **25–44**: Moderate fall risk — Implement standard fall prevention interventions
- **≥45**: High fall risk — Implement high-risk fall prevention protocol (bed alarm, non-skid footwear, close supervision during transfers, signage, etc.)

## Fall Precautions by Risk Level
- **Low Risk**: Standard safety measures; orient to environment; ensure call light within reach
- **Moderate Risk**: Low bed, non-skid footwear, ambulatory aid within reach, toileting schedule, fall risk signage
- **High Risk**: All moderate-risk interventions PLUS: bed alarm, 1:1 or close supervision during transfers and ambulation, physical therapy consult, medication review for sedating/anticholinergic agents, consider sitters

## References
- Morse JM, Morse RM, Tylko SJ. Development of a scale to identify the fall-prone patient. Can J Aging. 1989;8(4):366-377.
- Morse JM. Preventing Patient Falls. Sage Publications; 1997.

## How to Run

python "Morse Fall Scale/scripts/main.py" --patient_id <PATIENT_ID>
