---
name: Young Mania Rating Scale (YMRS)
description: A clinician-rated 11-item scale used to measure the severity of manic symptoms in patients with bipolar disorder. Four items (Irritability, Speech, Language-Thought Disorder, Disruptive-Aggressive Behavior) are weighted double (0-8), and seven items are scored 0-4. Total score ranges from 0-60.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Total YMRS score (0-60)
  - name: severity
    type: string
    description: Clinical severity category based on total score
---

# Young Mania Rating Scale (YMRS)

## Description
The Young Mania Rating Scale (YMRS) is an 11-item clinician-rated instrument designed to assess the severity of manic symptoms. It is the gold-standard rating scale for mania in clinical trials and practice. The scale is based on the patient's subjective self-report over the previous 48 hours and the clinician's behavioral observations during the interview.

## Clinical Use Case
- Assess severity of manic episodes in bipolar disorder
- Monitor treatment response over time
- Establish baseline severity to guide pharmacologic intervention intensity
- Differentiate degrees of mania severity

## Scoring

### Items Scored 0-4:
1. **Elevated Mood** - Degree of mood elevation/euphoria
2. **Increased Motor Activity/Energy** - Level of psychomotor activation
3. **Sexual Interest** - Increase in sexual drive or interest
4. **Sleep** - Reduction in sleep amount/quality
5. **Content** - Presence of delusional or pathologic content
6. **Appearance** - Grooming, dress, and presentation
7. **Insight** - Awareness of illness and need for treatment

### Items Scored 0-8 (Double-Weighted):
8. **Irritability** - Degree of irritable mood and behavioral response
9. **Speech (Rate and Amount)** - Rate, amount, and pressured quality of speech
10. **Language-Thought Disorder** - Formal thought disorder (flight of ideas, tangentiality, loosening of associations)
11. **Disruptive-Aggressive Behavior** - Disruptive, intrusive, or aggressive behavior

### Total Score Interpretation:
| Score Range | Severity |
|-------------|----------|
| 0-7 | Normal/Remission |
| 8-14 | Minimal/Mild mania |
| 15-25 | Moderate mania |
| 26-37 | Marked/Severe mania |
| 38-60 | Extremely severe mania |

## Calculation Steps
1. Query the EHR for admission records (chief complaints, present illness, physical examination)
2. Query examination reports for psychiatric assessment findings
3. Query vital signs for physiological markers of activation
4. Score each of the 11 YMRS items based on extracted clinical features using standardized anchors
5. Sum all item scores for the total YMRS score
6. Classify severity based on total score

## How to Run
bash
python Young\ Mania\ Rating\ Scale\ \(YMRS\)/scripts/main.py --patient_id <PATIENT_ID>


## References
- Young RC, Biggs JT, Ziegler VE, Meyer DA. A rating scale for mania: reliability, validity and sensitivity. Br J Psychiatry. 1978;133:429-435.
- Fredman L, et al. Clinician-rated scales for bipolar disorder: a review of their use in clinical practice. Psychopharmacology (Berl). 2020.