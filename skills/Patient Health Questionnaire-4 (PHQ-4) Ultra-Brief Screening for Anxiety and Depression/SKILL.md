---
name: Patient Health Questionnaire-4 (PHQ-4)
description: Ultra-brief screening tool for anxiety and depression combining PHQ-2 (depression) and GAD-2 (anxiety) subscales
inputs:
  - name: patient_id
    type: string
    description: Unique patient identifier in the EHR system
outputs:
  - name: phq2_score
    type: integer
    description: PHQ-2 depression subscale score (0-6)
  - name: gad2_score
    type: integer
    description: GAD-2 anxiety subscale score (0-6)
  - name: phq4_total
    type: integer
    description: PHQ-4 total score (0-12)
  - name: depression_screen
    type: string
    description: Depression screening result (Positive if PHQ-2 >= 3)
  - name: anxiety_screen
    type: string
    description: Anxiety screening result (Positive if GAD-2 >= 3)
  - name: overall_screen
    type: string
    description: Overall psychological distress level based on PHQ-4 total
---

# Patient Health Questionnaire-4 (PHQ-4)

## Description
The PHQ-4 is an ultra-brief screening tool that combines the PHQ-2 (2-item depression subscale) and the GAD-2 (2-item anxiety subscale) into a single 4-item questionnaire. It is designed for rapid dual screening of depression and anxiety in clinical settings.

## Clinical Use Case
The PHQ-4 is ideal for busy clinical settings where a quick screen for both depression and anxiety is needed. It serves as an initial triage tool:
- Positive screens should be followed up with full diagnostic instruments (PHQ-9 for depression, GAD-7 for anxiety)
- Useful in primary care, outpatient clinics, and as part of routine health assessments
- Recommended when time constraints preclude longer screening tools

## Questionnaire Items
Over the last 2 weeks, how often have you been bothered by the following problems?

**Anxiety subscale (GAD-2):**
1. Feeling nervous, anxious, or on edge
2. Not being able to stop or control worrying

**Depression subscale (PHQ-2):**
3. Feeling down, depressed, or hopeless
4. Little interest or pleasure in doing things

**Response options:**
- 0 = Not at all
- 1 = Several days
- 2 = More than half the days
- 3 = Nearly every day

## Calculation Steps
1. Score each item 0-3 based on frequency
2. GAD-2 Score = Item 1 + Item 2 (range 0-6)
3. PHQ-2 Score = Item 3 + Item 4 (range 0-6)
4. PHQ-4 Total = GAD-2 + PHQ-2 (range 0-12)

## Interpretation

**Subscale thresholds:**
- PHQ-2 ≥ 3: Positive screen for depression → follow up with PHQ-9
- GAD-2 ≥ 3: Positive screen for anxiety → follow up with GAD-7

**PHQ-4 Total Score Interpretation:**
- 0-2: No significant psychological distress
- 3-5: Mild psychological distress
- 6-8: Moderate psychological distress
- 9-12: Severe psychological distress

**Note:** PHQ-4 total ≥ 6 suggests clinically relevant psychological distress warranting further assessment with PHQ-9 and/or GAD-7.

## References
1. Kroenke K, Spitzer RL, Williams JBW, Löwe B. An ultra-brief screening scale for anxiety and depression: the PHQ-4. Psychosomatics. 2009;50(6):613-621.
2. Löwe B, Wahl I, Rose M, et al. A 4-item measure of depression and anxiety: validation and standardization of the Patient Health Questionnaire-4 (PHQ-4) in the general population. J Affect Disord. 2010;122(1-2):86-95.
3. Kroenke K, Spitzer RL, Williams JBW. The Patient Health Questionnaire-2: validity of a two-item depression screener. Med Care. 2003;41(11):1284-1292.

## How to Run
Execute the following command to calculate the PHQ-4 for a specific patient:

bash
python "Patient Health Questionnaire-4 (PHQ-4) Ultra-Brief Screening for Anxiety and Depression/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Retrieve clinical data from the EHR (admission records and examination reports)
2. Derive PHQ-4 item scores from documented symptom descriptions
3. Calculate PHQ-2, GAD-2, and PHQ-4 total scores
4. Provide screening interpretation and follow-up recommendations