---
name: Modified Rankin Score-9Q (mRS-9Q)
description: >
  A structured 9-question decision-tree instrument to determine
  the modified Rankin Scale (mRS) score, assessing pre-stroke
  functional status and degree of disability.
inputs:
  - name: symptoms_at_all
    type: boolean
    description: >
      Before the stroke, did the patient have any symptoms at all?
      (No → mRS 0)
  - name: symptoms_affect_activities
    type: boolean
    description: >
      Did symptoms affect ability to do daily activities or lifestyle?
      (No → mRS 1)
  - name: manage_affairs_without_help
    type: boolean
    description: >
      Was the patient able to manage own affairs without help from another person?
      (Yes → mRS 2)
  - name: needed_help_managing_affairs
    type: boolean
    description: >
      Did the patient need help from another person in managing affairs?
      (Yes → continue to Q5)
  - name: needed_help_body_care
    type: boolean
    description: >
      Did the patient need help with bodily care (bathing, toileting, dressing)?
      (No → mRS 3)
  - name: walk_without_help
    type: boolean
    description: >
      Was the patient able to walk without help from another person?
      (Yes → mRS 3)
  - name: walk_at_all_with_help
    type: boolean
    description: >
      Was the patient able to walk at all, even with help from another person?
      (Yes → mRS 4)
  - name: get_out_of_bed_alone
    type: boolean
    description: >
      Was the patient able to get out of bed on their own?
      (Yes → mRS 4)
  - name: bedridden_incontinent_constant_care
    type: boolean
    description: >
      Was the patient bedridden, incontinent, and needing constant nursing care?
      (Yes → mRS 5)
outputs:
  - name: mrs_score
    type: integer
    description: >
      Modified Rankin Scale score (0-5) reflecting pre-stroke functional status.
      0 = No symptoms; 1 = Symptoms without significant disability;
      2 = Slight disability; 3 = Moderate disability;
      4 = Moderately severe disability; 5 = Severe disability.
---

# Modified Rankin Score-9Q (mRS-9Q)

## Description
The mRS-9Q is a structured, validated 9-question binary decision-tree
questionnaire used to determine a patient's modified Rankin Scale (mRS) score.
It was developed by Bruno et al. (2010) to improve inter-rater reliability of
mRS assessment. When used for stroke patients, it is typically administered
to assess pre-stroke (baseline) functional status, which is critical for
treatment decision-making (e.g., thrombolysis, thrombectomy eligibility)
and prognostication.

## Clinical Use Case
- Establishing pre-stroke baseline function before initiating acute stroke
  reperfusion therapy (tPA, mechanical thrombectomy)
- Framing goals-of-care discussions with patients and families
- Stratifying patients in stroke clinical trials
- Assessing functional outcome at follow-up (post-stroke version)

## Calculation Steps
The mRS-9Q uses a branching binary (yes/no) decision tree:

1. **Q1**: Before the stroke, did the patient have any symptoms at all?
   - No → **mRS 0** (No symptoms at all)
   - Yes → Q2

2. **Q2**: Did symptoms affect ability to do daily activities or lifestyle?
   - No → **mRS 1** (Symptoms but no significant disability)
   - Yes → Q3

3. **Q3**: Was the patient able to manage own affairs without help from another person?
   - Yes → **mRS 2** (Slight disability, unable to carry out some activities but independent)
   - No → Q4

4. **Q4**: Did the patient need help from another person in managing affairs?
   - Yes → Q5
   - No → **mRS 2** (Clarification: slight disability)

5. **Q5**: Did the patient need help with bodily care (bathing, toileting, dressing)?
   - No → **mRS 3** (Moderate disability, needs some help but can walk without assistance)
   - Yes → Q6

6. **Q6**: Was the patient able to walk without help from another person?
   - Yes → **mRS 3** (Moderate disability)
   - No → Q7

7. **Q7**: Was the patient able to walk at all, even with help from another person?
   - Yes → **mRS 4** (Moderately severe disability, unable to walk/attend to bodily needs without assistance)
   - No → Q8

8. **Q8**: Was the patient able to get out of bed on their own?
   - Yes → **mRS 4**
   - No → Q9

9. **Q9**: Was the patient bedridden, incontinent, and needing constant nursing care?
   - Yes → **mRS 5** (Severe disability)
   - No → **mRS 4** (Default to moderately severe disability)

## Interpretation
| mRS Score | Category | Description |
|-----------|----------|-------------|
| 0 | No symptoms | No symptoms at all |
| 1 | No significant disability | Symptoms but able to carry out all usual activities |
| 2 | Slight disability | Unable to carry out some previous activities but independent |
| 3 | Moderate disability | Requiring some help but able to walk without assistance |
| 4 | Moderately severe disability | Unable to walk and attend to bodily needs without assistance |
| 5 | Severe disability | Bedridden, incontinent, requires constant nursing care |

A pre-stroke mRS of 0-1 generally supports aggressive intervention (tPA/thrombectomy).
Pre-stroke mRS ≥ 2 may influence risk-benefit discussions and eligibility for
some interventions.

## How to Run
bash
python "Modified Rankin Score-9Q mRS-9Q/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Bruno A, Shah N, Lin C, et al. Improving modified Rankin Scale assessment
  with a simplified questionnaire. Stroke. 2010;41(6):1194-1198.
- Bruno A, Akinwuntan AE, Lin C, et al. Simplified modified Rankin Scale
  questionnaire: reproducibility over the telephone and validation with
  quality of life. Stroke. 2011;42(8):2276-2279.
- Quinn TJ, Lees KR, Hardemark HG, et al. Initial experience of a digital
  training resource for modified Rankin Scale assessment in clinical trials.
  Stroke. 2007;38(7):2257-2261.
