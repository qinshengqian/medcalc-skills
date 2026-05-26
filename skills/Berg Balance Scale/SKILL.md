---
name: Berg Balance Scale
description: Assesses static and dynamic balance abilities in older adults across 14 tasks, each scored 0-4, for a maximum total of 56 points. Lower scores indicate greater balance impairment and higher fall risk.
inputs:
  - name: patient_id
    type: string
    description: Unique patient identifier used to retrieve clinical data from the EHR database
outputs:
  - name: total_score
    type: integer
    description: Total Berg Balance Scale score (0-56)
  - name: fall_risk_category
    type: string
    description: Fall risk classification based on total score (low/medium/high)
---

# Berg Balance Scale (BBS)

## Description
The Berg Balance Scale (BBS) is a 14-item objective measure designed to assess static and dynamic balance abilities in older adults. Each item is scored on a 5-point ordinal scale (0-4), yielding a maximum total score of 56 points. It evaluates balance across a range of functional tasks including sitting, standing, reaching, turning, stepping, and more challenging stance positions.

## Clinical Use Case
The BBS is used to:
- Quantify balance impairment in community-dwelling older adults
- Identify individuals at risk for falls
- Monitor changes in balance over time or following interventions
- Guide rehabilitation planning by identifying specific balance deficits

## Data Sources
The calculator retrieves balance assessment data from three sources (in priority order):
1. **examination_report** (exam_type IN ('Rehabilitation', 'Physical Therapy Evaluation', 'Physical Therapy', 'Physical therapy assessment', 'Functional assessment', 'Functional Mobility Evaluation')) – preferred source with structured exam_findings. If findings contain a direct BBS score (e.g., 'Balance score 42/56'), the total score is extracted directly rather than scored item-by-item.
2. **admission_record** (special_examination, 'Balance and mobility:' section) – most detailed fallback when no Rehabilitation/PT examination exists
3. **admission_record** (document_content, 'Functional mobility (observed):' or 'Functional status:' section) – additional fallback

## Calculation Steps
1. Retrieve the patient's rehabilitation or physical therapy evaluation from examination_report (exam_type IN ('Rehabilitation', 'Physical Therapy Evaluation')); if not found, extract the 'Functional mobility (observed)' section from admission_record.document_content
2. Score each of the 14 BBS items based on the clinical findings using sentence-level context matching:

| Item | Task | 0 | 1 | 2 | 3 | 4 |
|------|------|---|---|---|---|---|
| 1 | Sitting to standing | Needs moderate/max assist | Needs minimal assist | Able after several tries using hands | Able independently using hands | Able without hand use |
| 2 | Standing unsupported | Unable 30 sec | Several tries for 30 sec | 30 sec unsupported | 2 min with supervision | 2 min safely |
| 3 | Sitting unsupported | Unable | 10 sec | 30 sec | 2 min supervised | 2 min safely |
| 4 | Standing to sitting | Needs assist | Uncontrolled descent | Uses back of legs | Controls descent using hands | Sits safely, minimal hand use |
| 5 | Transfers | Needs 2-person assist | Needs 1-person assist | Verbal cueing/supervision | Needs hands definitely | Minor use of hands |
| 6 | Standing with eyes closed | Needs assist | <3 sec eyes closed | 3 sec | 10 sec supervised | 10 sec safely |
| 7 | Standing with feet together | Needs assist to position | 15 sec with help | <30 sec independently | 1 min supervised | 1 min safely |
| 8 | Reaching forward | Needs assist | Supervised reach | >5 cm safely | >12.5 cm safely | >25 cm confidently |
| 9 | Pick up object | Needs assist | Supervised reach | 2-5 cm from object | Picks up with supervision | Picks up easily |
| 10 | Turning to look behind | Needs assist | Needs supervision | Turns sideways only | Turns both sides with sway | Turns both sides, good weight shift |
| 11 | Turn 360° | Needs assist | Close supervision | Slowly (>4 sec both) | ≤4 sec one direction | ≤4 sec both directions |
| 12 | Alternate foot on stool | Needs assist | 2 steps, minimal assist | 4 steps without assist | 8 steps >20 sec | 8 steps ≤20 sec |
| 13 | Standing one foot in front | Needs assist/loses balance | Steps, holds with help 15 sec | Small step, holds 1 sec | Tandem, holds a few sec | Tandem, holds 30 sec |
| 14 | Standing on one leg | Needs assist | Tries, <3 sec | 1-4 sec | 5-10 sec | >10 sec |

3. Sum all 14 item scores for the total BBS score (0-56)
4. Classify fall risk based on total score

## Interpretation
| Score Range | Fall Risk Category | Interpretation |
|-------------|-------------------|----------------|
| 41-56 | Low | Low fall risk; independent balance |
| 21-40 | Medium | Moderate fall risk; may need assistance with some balance tasks |
| 0-20 | High | High fall risk; likely wheelchair-bound or requiring significant assistance |

**Note:** A cutoff of ≤45 is also commonly used to identify individuals at increased risk for falls. Scores just below 45 warrant close attention and preventive interventions.

## How to Run
bash
python "Berg Balance Scale/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Berg KO, Wood-Dauphinee SL, Williams JI, Maki B. Measuring balance in the elderly: validation of an instrument. Can J Public Health. 1992;83 Suppl 2:S7-11.
2. Berg K, Wood-Dauphinee S, Williams JI. The Balance Scale: reliability assessment with elderly residents and patients with an acute stroke. Scand J Rehabil Med. 1995;27(1):27-36.
3. Muir SW, Berg K, Chesworth B, Speechley M. Use of the Berg Balance Scale for predicting multiple falls in community-dwelling elderly people: a prospective study. Phys Ther. 2008;88(4):449-459.