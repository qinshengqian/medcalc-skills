---
name: Hamilton Depression Rating Scale (HAM-D)
description: Clinician-rated 17-item scale measuring severity of depressive symptoms including mood, guilt, suicide, insomnia, work/interests, retardation, agitation, anxiety, somatic symptoms, and insight.
inputs:
  - name: patient_id
    type: string
    description: Unique patient identifier used to retrieve clinical data from the EHR
outputs:
  - name: hamd_total
    type: integer
    description: Total HAM-D score (sum of 17 items, range 0-50)
  - name: severity
    type: string
    description: Severity classification based on total score
---

# Hamilton Depression Rating Scale (HAM-D)

## Description
The Hamilton Depression Rating Scale (HAM-D) is the most widely used clinician-administered depression assessment scale. The original version contains 21 items, but scoring is based only on the first 17 items. It is used to quantify the severity of depressive symptoms and track treatment response over time.

## Clinical Use Case
The HAM-D is used when a clinician needs to:
- Establish a baseline severity of depression before initiating treatment
- Complement self-reported measures (e.g., PHQ-9) with clinician-rated observations
- Track treatment response objectively over time
- Document clinical observations including affect, psychomotor changes, and functional impairment

## Calculation Steps

The 17 scored items and their scoring ranges:

| Item | Description | Score Range |
|------|-------------|-------------|
| 1. Depressed mood | Gloomy attitude, pessimism, sadness, tendency to weep | 0-4 |
| 2. Feelings of guilt | Self-reproach to delusions/hallucinations of guilt | 0-4 |
| 3. Suicide | Feels life not worth living to attempts at suicide | 0-4 |
| 4. Initial insomnia | Difficulty falling asleep | 0-2 |
| 5. Middle insomnia | Waking during the night | 0-2 |
| 6. Late insomnia | Early morning awakening | 0-2 |
| 7. Work and interests | Loss of interest to unable to work | 0-4 |
| 8. Retardation | Slowness of thought/speech/activity | 0-4 |
| 9. Agitation | Restlessness associated with anxiety | 0-2 |
| 10. Psychiatric anxiety | Tension and irritability to fears | 0-4 |
| 11. Somatic anxiety | GI, cardiovascular, respiratory, GU symptoms | 0-4 |
| 12. GI somatic symptoms | Loss of appetite, constipation | 0-2 |
| 13. General somatic symptoms | Heaviness, fatigue, loss of energy | 0-2 |
| 14. Genital symptoms | Loss of libido, menstrual disturbances | 0-2 |
| 15. Hypochondriasis | Bodily self-absorption to delusions | 0-4 |
| 16. Weight loss | Slight to obvious/severe | 0-2 |
| 17. Insight | No loss to complete loss | 0-2 |

### Key Scoring Rules
- **Depressed mood**: 0=absent, 1=sadness, 2=occasional weeping, 3=frequent weeping, 4=extreme
- **Feelings of guilt**: 0=absent, 1=self-reproach, 2=ideas of guilt, 3=punishment delusions, 4=guilt hallucinations
- **Suicide**: 0=absent, 1=life not worth living, 2=wishes dead, 3=suicidal ideas/gestures, 4=attempts
- **Insomnia items (3)**: 0=absent, 1=occasional, 2=frequent
- **Work and interests**: 0=no difficulty, 1=feelings of incapacity, 2=loss of interest/decreased social activities, 3=decreased productivity, 4=unable to work
- **Retardation**: 0=absent, 1=slight at interview, 2=obvious at interview, 3=interview difficult, 4=complete stupor
- **Agitation**: 0=absent, 1=mild, 2=severe
- **Psychiatric anxiety**: 0=absent, 1=tension/irritability, 2=worrying about minor matters, 3=apprehensive attitude, 4=fears
- **Somatic anxiety**: 0=absent, 1=mild, 2=moderate, 3=severe, 4=incapacitating
- **GI/General/Genital somatic**: 0=absent, 1=mild, 2=severe
- **Hypochondriasis**: 0=absent, 1=bodily self-absorption, 2=preoccupation with health, 3=querulous attitude, 4=hypochondriacal delusions
- **Weight loss**: 0=none, 1=slight, 2=obvious/severe
- **Insight**: 0=no loss, 1=partial/doubtful, 2=loss of insight

### Data Extraction from EHR
The script extracts clinical findings from the examination_report table, specifically the exam_findings and intact_exam_report fields, and maps documented symptoms to HAM-D item scores using keyword matching.

## Interpretation

| HAM-D Total Score | Severity |
|-------------------|----------|
| 0-7 | Remission / Normal |
| 8-13 | Mild depression |
| 14-17 | Mild to moderate depression |
| 18-24 | Moderate to severe depression |
| >24 | Severe depression |

### Treatment Response Definitions
- **Response**: ≥50% decrease in HAM-D score from baseline
- **Remission**: HAM-D score ≤7

## How to Run
bash
python "Hamilton Depression Rating Scale (HAM-D)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Hamilton M. A rating scale for depression. J Neurol Neurosurg Psychiatry. 1960;23:56-62.
- MDCalc: https://www.mdcalc.com/calc/10043/hamilton-depression-rating-scale-hamd