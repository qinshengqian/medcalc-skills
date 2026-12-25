---
name: Modified Rankin Scale for Neurologic Disability
description: Assesses both pre-stroke baseline and current level of disability using the Modified Rankin Scale (mRS), ranging from 0 (no symptoms) to 6 (death).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: pre_stroke_mrs
    type: object
    description: Pre-stroke baseline mRS score and category
  - name: current_mrs
    type: object
    description: Current/post-stroke mRS score and category
---

# Modified Rankin Scale for Neurologic Disability

## Description
The Modified Rankin Scale (mRS) is a commonly used clinical scale to measure the degree of disability or dependence in the daily activities of people who have suffered a stroke or other causes of neurological disability. It is the most widely used outcome measure in stroke clinical trials.

## Clinical Use Case
Used to establish baseline functional status before a stroke event (pre-morbid mRS) and to track functional outcomes after stroke. A pre-stroke mRS ≤ 1 is typically required for eligibility for acute stroke interventions including IV thrombolysis and mechanical thrombectomy. Pre-stroke mRS ≥ 2 may influence treatment decisions regarding aggressive reperfusion therapy.

## Scoring Criteria
| Score | Description |
|-------|------------|
| 0 | No symptoms at all |
| 1 | No significant disability despite symptoms; able to carry out all usual duties and activities |
| 2 | Slight disability; unable to carry out all previous activities but able to look after own affairs without assistance |
| 3 | Moderate disability; requiring some help, but able to walk without assistance |
| 4 | Moderately severe disability; unable to walk without assistance and unable to attend to own bodily needs without assistance |
| 5 | Severe disability; bedridden, incontinent, and requires constant nursing care and attention |
| 6 | Dead |

## Calculation Steps
1. Query the EHR for the patient's admission record, specifically the present illness, past medical history, personal history, and document content.
2. Separate baseline (pre-stroke) functional status text from current (post-stroke) functional status text:
   - Past medical history is used primarily for baseline assessment
   - Present illness and document content are parsed for both baseline and current indicators
   - Sentences with baseline/pre-morbid keywords are extracted for pre-stroke mRS
   - Sentences with current/post-stroke keywords are extracted for current mRS
3. Apply pattern matching to determine the appropriate mRS score for each time point.
4. Output both pre-stroke baseline and current mRS scores.

## Interpretation
- mRS 0-1: Good functional outcome; patient was fully independent
- mRS 2: Mild disability; some limitation but still independent in self-care
- mRS 3-5: Significant disability requiring assistance
- mRS 6: Death
- Pre-stroke mRS 0-1: Favorable baseline for aggressive acute stroke intervention
- Pre-stroke mRS ≥2: May warrant more cautious approach to aggressive interventions

## How to Run
bash
python "Modified Rankin Scale for Neurologic Disability/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Rankin J. Cerebral vascular accidents in patients over the age of 60. Scott Med J. 1957;2(5):200-215.
- Bonita R, Beaglehole R. Modification of Rankin Scale: Recovery of motor function after stroke. Stroke. 1988;19(12):1497-1500.
- van Swieten JC, Koudstaal PJ, Visser MC, Schouten HJ, van Gijn J. Interobserver agreement for the assessment of handicap in stroke patients. Stroke. 1988;19(5):604-607.