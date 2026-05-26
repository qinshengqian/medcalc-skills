---
name: Hamilton Depression Rating Scale (HAM-D)
description: Clinician-rated 17-item scale measuring severity of depressive symptoms based on clinical interview and observation
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: ham_d_total
    type: integer
    description: Total HAM-D score (0-50 range for 17-item)
  - name: severity
    type: string
    description: Severity classification based on total score
  - name: item_scores
    type: object
    description: Individual item scores with labels
---

# Hamilton Depression Rating Scale (HAM-D)

## Description
The Hamilton Depression Rating Scale (HAM-D or HDRS) is the most widely used clinician-administered depression assessment scale. The original 17-item version evaluates the severity of depressive symptoms through a semi-structured clinical interview. Unlike self-report measures (e.g., PHQ-9), the HAM-D incorporates clinician observations of behavior and affect during the interview, providing a complementary perspective on symptom severity.

## Clinical Use Case
- Establishing a clinician-rated baseline for depression severity
- Tracking treatment response over time in clinical trials and practice
- Complementing self-report measures (PHQ-9) with clinician observations
- Particularly useful when clinician observations (e.g., constricted affect, psychomotor changes) may not be fully captured by self-report

## Calculation Steps
The 17-item HAM-D is scored by summing individual item ratings:

| Item | Description | Score Range |
|------|-------------|-------------|
| 1 | Depressed Mood | 0-4 |
| 2 | Guilt | 0-4 |
| 3 | Suicide | 0-4 |
| 4 | Insomnia Early | 0-2 |
| 5 | Insomnia Middle | 0-2 |
| 6 | Insomnia Late | 0-2 |
| 7 | Work and Activities | 0-4 |
| 8 | Retardation | 0-4 |
| 9 | Agitation | 0-4 |
| 10 | Anxiety Psychic | 0-4 |
| 11 | Anxiety Somatic | 0-4 |
| 12 | Somatic Symptoms GI | 0-2 |
| 13 | Somatic Symptoms General | 0-2 |
| 14 | Genital Symptoms | 0-2 |
| 15 | Hypochondriasis | 0-4 |
| 16 | Weight Loss | 0-2 |
| 17 | Insight | 0-2 |

Data sources from EHR:
- Psychiatric evaluation / examination report findings (mental status exam, symptom descriptions)
- Diagnostic records (depression, anxiety diagnoses)
- Vital signs (weight for weight loss item)
- Previous screening results (PHQ-9 item 9 for suicide item)

## Interpretation
| Total Score | Severity |
|-------------|----------|
| 0-7 | Normal / No depression |
| 8-13 | Mild depression |
| 14-18 | Moderate depression |
| 19-22 | Severe depression |
| ≥23 | Very severe depression |

## References
- Hamilton M. A rating scale for depression. J Neurol Neurosurg Psychiatry. 1960;23:56-62.
- American Psychiatric Association. Practice Guideline for the Treatment of Patients With Major Depressive Disorder, 3rd Edition.

## How to Run
bash
python "Hamilton Depression Rating Scale HAM-D/scripts/main.py" --patient_id <PATIENT_ID>
