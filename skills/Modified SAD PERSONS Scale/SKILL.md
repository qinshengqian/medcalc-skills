---
name: Modified SAD PERSONS Scale
description: A 10-item suicide risk assessment scale used to stratify patients into low, medium, or high risk categories based on demographic, clinical, and social factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve clinical data from the EHR database.
outputs:
  - name: score
    type: integer
    description: Total Modified SAD PERSONS Score (0-10)
  - name: risk_level
    type: string
    description: Suicide risk stratification (Low/Medium/High)
---

# Modified SAD PERSONS Scale

## Description
The Modified SAD PERSONS Scale (Hockberger & Rothstein, 1988) is a 10-item mnemonic-based tool used to assess suicide risk in clinical settings, particularly emergency departments. Each item is scored 1 if present and 0 if absent, yielding a total score from 0 to 10.

## Clinical Use Case
This scale is indicated when a patient screens positive for depressive symptoms (e.g., PHQ-9 ≥ moderate) and a structured suicide risk assessment is warranted. It helps clinicians systematically evaluate key risk factors and determine whether urgent safety planning or routine outpatient follow-up is appropriate.

## Calculation Steps
The 10 items of the Modified SAD PERSONS Scale are:

| Letter | Criterion | Score | Source
|--------|-----------|-------|--------|
| **S** | Male sex | 1 if male, 0 if female | patient_information.gender |
| **A** | Age < 20 or > 49 years | 1 if in range, 0 otherwise | examination_report.patient_age |
| **D** | Depression or Hopelessness | 1 if present, 0 if absent | diagnostic_record / clinical narrative |
| **P** | Previous Suicide Attempts | 1 if yes, 0 if no | clinical narrative / past_medical_history |
| **E** | Excessive Alcohol or Drug Use | 1 if yes, 0 if no | diagnostic_record / personal_history |
| **R** | Rational Thinking Loss / Psychosis | 1 if yes, 0 if no | diagnostic_record / exam_findings |
| **S** | Separated, Divorced, or Widowed | 1 if yes, 0 if no | patient_information.marriage_status |
| **O** | Organized Suicide Plan | 1 if yes, 0 if no | exam_findings / clinical narrative |
| **N** | No (Lack of) Social Supports | 1 if lacks supports, 0 if adequate | clinical narrative / personal_history |
| **S** | Stated Future Intent to Harm Self | 1 if yes, 0 if no | exam_findings / clinical narrative |

**Total Score** = Sum of all 10 items (range 0–10)

## Interpretation

| Score Range | Risk Level | Recommended Action |
|-------------|------------|-------------------|
| 0–4 | Low risk | May discharge with outpatient follow-up |
| 5–6 | Medium risk | Urgent psychiatric consultation; consider admission |
| 7–10 | High risk | Psychiatric admission strongly recommended |

## References
- Hockberger RS, Rothstein RJ. Assessment of suicide potential by nonpsychiatrists using the SAD PERSONS score. J Emerg Med. 1988;6(2):99-107.
- Cochrane-Brink KA, Lofchy JS, Sakinofsky I. Clinical rating scales in suicide risk assessment. Gen Hosp Psychiatry. 2000;22(6):445-51.

## How to Run
bash
python "Modified SAD PERSONS Scale/scripts/main.py" --patient_id <PATIENT_ID>
