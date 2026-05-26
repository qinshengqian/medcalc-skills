---
name: NIH Stroke Scale/Score (NIHSS)
description: Quantifies stroke severity based on 15 neurological examination items to establish a baseline for tracking and decision-making.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: nihss_total_score
    type: integer
    description: Total NIHSS score (range 0-42)
  - name: severity_classification
    type: string
    description: Stroke severity classification based on total score
  - name: item_scores
    type: object
    description: Individual scores for each of the 15 NIHSS items
---

# NIH Stroke Scale/Score (NIHSS)

## Description
The NIH Stroke Scale (NIHSS) is a 15-item neurological examination scale used to quantify the severity of stroke. It assesses level of consciousness, gaze, visual fields, facial palsy, motor function (arms and legs), ataxia, sensory, language, dysarthria, and extinction/inattention. Scores range from 0 (no deficit) to 42 (most severe).

## Clinical Use Case
- Establishing a baseline deficit severity in acute stroke
- Guidarding thrombolytic and endovascular therapy decisions
- Tracking neurological changes over time
- Predicting outcomes and prognosis

## Calculation Steps
1. Query patient admission record for neurological examination findings
2. Query vital signs for blood pressure and other parameters
3. Query examination reports (CT/MRI) for imaging correlates
4. Query laboratory results for glucose and coagulation status
5. Score each of the 15 NIHSS items based on clinical findings:
   - Item 1a: Level of Consciousness (0-3)
   - Item 1b: LOC Questions - month and age (0-2)
   - Item 1c: LOC Commands - open/close eyes, grip/release (0-2)
   - Item 2: Best Gaze (0-2)
   - Item 3: Visual Fields (0-3)
   - Item 4: Facial Palsy (0-3)
   - Item 5a: Motor Arm - Left (0-4)
   - Item 5b: Motor Arm - Right (0-4)
   - Item 6a: Motor Leg - Left (0-4)
   - Item 6b: Motor Leg - Right (0-4)
   - Item 7: Limb Ataxia (0-2)
   - Item 8: Sensory (0-2)
   - Item 9: Best Language (0-3)
   - Item 10: Dysarthria (0-2)
   - Item 11: Extinction/Inattention (0-2)
6. Sum all item scores for total NIHSS score
7. Classify severity based on total score

## Interpretation
| Score Range | Severity | Description |
|-------------|----------|-------------|
| 0 | No stroke symptoms | No detectable deficit |
| 1-4 | Minor stroke | Minor neurological deficit |
| 5-15 | Moderate stroke | Moderate deficit, may need rehabilitation |
| 16-20 | Moderate-to-severe stroke | Significant deficit |
| 21-42 | Severe stroke | Major neurological deficit, poor prognosis |

## Key Decision Thresholds
- NIHSS ≥ 6: Strong consideration for endovascular thrombectomy (with large vessel occlusion)
- NIHSS > 25: Very severe stroke, careful consideration of intervention risks/benefits
- Change of ≥ 2 points: Clinically significant neurological change
- NIHSS ≤ 5: May consider IV tPA but benefits must be weighed against risks

## References
- Brott T, et al. Measurements of acute cerebral infarction: a clinical examination scale. Stroke. 1989;20(7):864-870.
- Adams HP Jr, et al. Guidelines for the early management of adults with ischemic stroke. Stroke. 2007;38(5):1655-1711.

## How to Run
bash
python NIH Stroke Scale Score NIHSS/scripts/main.py --patient_id <PATIENT_ID>
