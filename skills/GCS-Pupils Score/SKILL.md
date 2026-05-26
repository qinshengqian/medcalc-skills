---
name: GCS-Pupils Score
description: Combines the Glasgow Coma Scale (GCS) with Pupil Reactivity Score (PRS) to provide an extended index of clinical severity in brain injury patients.
inputs:
  - name: gcs_eye
    type: integer
    description: GCS Eye opening response score (1-4)
  - name: gcs_verbal
    type: integer
    description: GCS Verbal response score (1-5)
  - name: gcs_motor
    type: integer
    description: GCS Motor response score (1-6)
  - name: pupil_reactivity
    type: string
    description: Pupil reactivity to light - 'both_reactive', 'one_unreactive', or 'both_unreactive'
outputs:
  - name: gcs_total
    type: integer
    description: Total Glasgow Coma Scale score (3-15)
  - name: prs
    type: integer
    description: Pupil Reactivity Score (0 for both reactive, 1 for one unreactive, 2 for both unreactive)
  - name: gcs_p
    type: integer
    description: GCS-Pupils Score (GCS total minus PRS, range 1-15)
---

# GCS-Pupils Score

## Description
The GCS-Pupils Score (GCS-P) combines the Glasgow Coma Scale (GCS) score with the Pupil Reactivity Score (PRS) into a single index that more accurately reflects clinical severity in patients with brain injury. It was developed by Brennan and Teasdale (2018) to bring together information about a patient's responsiveness (GCS) and the severity of structural brain damage as reflected by pupil responses.

## Clinical Use Case
The GCS-P is used in the assessment of patients with traumatic brain injury, subarachnoid hemorrhage, and other forms of acute brain damage. It provides greater discrimination at low GCS scores where pupil reactivity adds important prognostic information. It is particularly useful for predicting mortality and unfavorable outcomes.

## Calculation Steps
1. Calculate the total GCS score by summing the three components: Eye (1-4) + Verbal (1-5) + Motor (1-6). Range: 3-15.
2. Determine the Pupil Reactivity Score (PRS):
   - Both pupils reactive to light → PRS = 0
   - One pupil unreactive to light → PRS = 1
   - Both pupils unreactive to light → PRS = 2
3. Calculate GCS-P = GCS total − PRS. Range: 1-15.

## Interpretation
- A lower GCS-P score indicates more severe brain injury.
- GCS-P = 15 (GCS 15, both pupils reactive): best possible score, minimal severity.
- GCS-P = 1 (GCS 3, both pupils unreactive): worst possible score, extremely deep coma with no pupil reaction.
- The addition of pupil reactivity improves outcome prediction over GCS alone, especially at lower GCS scores.
- Mortality increases and favorable outcome decreases continuously as GCS-P decreases.

## How to Run
bash
python "GCS-Pupils Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Brennan PM, Murray GD, Teasdale GM. The GCS-Pupils score: an extended index of clinical severity in head injury. Journal of Neurotrauma. 2018;35(20):2403-2410. doi:10.1089/neu.2018.5634
- MDCalc: https://www.mdcalc.com/calc/10140/gcs-pupils-score
- Glasgow Coma Scale: https://www.glasgowcomascale.org/what-is-gcs-p/