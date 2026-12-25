---
name: Patient Health Questionnaire-4 (PHQ-4)
description: Ultra-brief screening tool for anxiety and depression combining PHQ-2 and GAD-2 subscales
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: phq2_score
    type: integer
    description: PHQ-2 subscale score (0-6) for depression screening
  - name: gad2_score
    type: integer
    description: GAD-2 subscale score (0-6) for anxiety screening
  - name: phq4_total
    type: integer
    description: PHQ-4 total score (0-12) for overall psychological distress
  - name: depression_screen
    type: string
    description: Whether depression screen is positive (PHQ-2 ≥ 3) or negative
  - name: anxiety_screen
    type: string
    description: Whether anxiety screen is positive (GAD-2 ≥ 3) or negative
  - name: distress_level
    type: string
    description: Overall distress severity level based on PHQ-4 total
---

# Patient Health Questionnaire-4 (PHQ-4)

## Description
The PHQ-4 is an ultra-brief screening tool that combines the PHQ-2 (Patient Health Questionnaire-2) and the GAD-2 (Generalized Anxiety Disorder-2) into a single 4-item instrument. It provides a rapid, simultaneous screen for both depression and anxiety in clinical settings.

## Clinical Use Case
The PHQ-4 is ideal for busy clinical settings where a quick, efficient screen for both depression and anxiety is needed. It is particularly useful in:
- Primary care and outpatient clinics as an initial triage screen
- Settings where time constraints preclude longer instruments
- Situations where both depression and anxiety must be evaluated simultaneously
- Follow-up screening after initial clinical presentation of mood/anxiety symptoms

## Questionnaire Items
Over the last 2 weeks, how often have you been bothered by the following problems?

| Item | Subscale | Question |
|------|----------|----------|
| 1 | GAD-2 (Anxiety) | Feeling nervous, anxious, or on edge |
| 2 | GAD-2 (Anxiety) | Not being able to stop or control worrying |
| 3 | PHQ-2 (Depression) | Feeling down, depressed, or hopeless |
| 4 | PHQ-2 (Depression) | Little interest or pleasure in doing things |

## Scoring
Each item is scored on a 4-point Likert scale:
- 0 = Not at all
- 1 = Several days
- 2 = More than half the days
- 3 = Nearly every day

### Subscale Scores
- **GAD-2 (Anxiety)**: Sum of items 1 + 2 (range 0–6)
- **PHQ-2 (Depression)**: Sum of items 3 + 4 (range 0–6)
- **PHQ-4 Total**: Sum of all 4 items (range 0–12)

## Interpretation

### Subscale Screening Thresholds
- **PHQ-2 ≥ 3**: Positive screen for depression → proceed to full PHQ-9 for diagnostic evaluation
- **GAD-2 ≥ 3**: Positive screen for anxiety → proceed to full GAD-7 for diagnostic evaluation

### Overall Distress Severity (PHQ-4 Total)
| Score | Severity |
|-------|----------|
| 0–2 | Normal / No significant distress |
| 3–5 | Mild distress |
| 6–8 | Moderate distress |
| 9–12 | Severe distress |

## Clinical Recommendations
- A positive screen on either subscale (≥3) warrants further evaluation with the full-length instrument (PHQ-9 or GAD-7)
- A PHQ-4 total ≥6 suggests moderate-to-severe psychological distress requiring clinical attention
- The PHQ-4 is a screening tool, not a diagnostic instrument; clinical confirmation is always required
- Suicidal ideation should always be assessed separately regardless of PHQ-4 score

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
1. Kroenke K, Spitzer RL, Williams JBW, Löwe B. An ultra-brief screening scale for anxiety and depression: the PHQ-4. Psychosomatics. 2009;50(6):613-621.
2. Löwe B, Wahl I, Rose M, et al. A 4-item measure of depression and anxiety: validation and standardization of the Patient Health Questionnaire-4 (PHQ-4) in the general population. J Affect Disord. 2010;122(1-2):86-95.
3. Kroenke K, Spitzer RL, Williams JBW. The Patient Health Questionnaire-2: validity of a two-item depression screener. Med Care. 2003;41(11):1284-1292.
4. Kroenke K, Spitzer RL, Williams JBW, Monahan PO, Löwe B. Anxiety disorders in primary care: prevalence, impairment, comorbidity, and detection. Ann Intern Med. 2007;146(5):317-325.