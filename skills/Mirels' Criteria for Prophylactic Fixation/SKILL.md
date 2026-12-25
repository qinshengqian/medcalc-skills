---
name: Mirels' Criteria for Prophylactic Fixation
description: Scores metastatic bone lesions to determine need for prophylactic stabilization before pathologic fracture occurs.
inputs:
  - name: lesion_site
    type: string
    description: Location of the lesion - 'upper_extremity', 'lower_extremity', or 'peritrochanteric'
  - name: lesion_type
    type: string
    description: Radiographic appearance - 'blastic', 'mixed', or 'lytic'
  - name: lesion_size
    type: string
    description: Cortical involvement as fraction - 'less_than_one_third', 'one_third_to_two_thirds', or 'greater_than_two_thirds'
  - name: pain_level
    type: string
    description: Pain severity - 'mild', 'moderate', or 'functional'
outputs:
  - name: total_score
    type: integer
    description: Total Mirels' score (4-12)
  - name: recommendation
    type: string
    description: Clinical recommendation based on score
---

# Mirels' Criteria for Prophylactic Fixation

## Description
Mirels' Criteria is a scoring system used to evaluate metastatic bone lesions and determine the need for prophylactic surgical stabilization before a pathologic fracture occurs. It was developed by Mirels in 1989 and remains the most widely used validated tool for this purpose.

## Clinical Use Case
Used when evaluating a patient with a known or suspected metastatic bone lesion to decide whether prophylactic internal fixation is warranted to prevent impending pathologic fracture. This is particularly relevant for lesions in weight-bearing bones where fracture would be catastrophic.

## Calculation Steps

Score each of the following four variables:

| Variable | 1 Point | 2 Points | 3 Points |
|----------|---------|----------|----------|
| Site | Upper extremity | Lower extremity | Peritrochanteric |
| Lesion type | Blastic/sclerotic | Mixed | Lytic |
| Lesion size (cortical involvement) | <1/3 | 1/3 to 2/3 | >2/3 |
| Pain | Mild | Moderate | Functional |

Sum all four scores to obtain the total Mirels' score (range: 4-12).

## Interpretation

| Score | Recommendation |
|-------|----------------|
| ≤7 | Radiation therapy; no prophylactic fixation indicated |
| 8 | Borderline; clinical judgment required; consider additional factors |
| ≥9 | Prophylactic stabilization strongly recommended |

A score of 9 or higher indicates a high risk of pathologic fracture and prophylactic surgical stabilization should be strongly considered. The original study reported 91% sensitivity at a cutoff of 8, with the recommendation threshold at 9 to improve specificity.

## How to Run
bash
python "Mirels' Criteria for Prophylactic Fixation/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Mirels H. Metastatic disease in long bones: A proposed scoring system for diagnosing impending pathologic fractures. Clin Orthop Relat Res. 1989;(249):256-264.
- Damron TA, Morgan H, Prakash D, Grant W, Aronowitz J, Heiner J. Critical evaluation of Mirels' rating system for impending pathologic fractures. Clin Orthop Relat Res. 2003;(415S):S201-S207.