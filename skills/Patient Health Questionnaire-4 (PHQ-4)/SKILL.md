---
name: Patient Health Questionnaire-4 (PHQ-4)
description: Ultra-brief screening tool for anxiety and depression combining the PHQ-2 (depression) and GAD-2 (anxiety) subscales
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: phq2_depression_score
    type: integer
    description: PHQ-2 depression subscale score (0-6)
  - name: gad2_anxiety_score
    type: integer
    description: GAD-2 anxiety subscale score (0-6)
  - name: phq4_total_score
    type: integer
    description: PHQ-4 total score (0-12)
  - name: depression_screen
    type: string
    description: Whether the depression screen is positive (score >= 3) or negative
  - name: anxiety_screen
    type: string
    description: Whether the anxiety screen is positive (score >= 3) or negative
  - name: overall_distress
    type: string
    description: Level of psychological distress based on total PHQ-4 score
---

# Patient Health Questionnaire-4 (PHQ-4)

## Description
The PHQ-4 is an ultra-brief, validated self-report screening tool that combines the PHQ-2 (2-item depression scale) and GAD-2 (2-item anxiety scale) into a single 4-item questionnaire. It provides a rapid assessment of both depression and anxiety symptom burden.

## Clinical Use Case
The PHQ-4 is ideal for busy clinical settings where time is limited but simultaneous screening for both depression and anxiety is needed. It is particularly useful in primary care, behavioral health intake, and any visit where mood and anxiety symptoms are suspected. A positive screen on either subscale warrants further evaluation with the full PHQ-9 (depression) or GAD-7 (anxiety).

## Calculation Steps

### Questionnaire Items
All items are scored on a 4-point Likert scale:
- 0 = Not at all
- 1 = Several days
- 2 = More than half the days
- 3 = Nearly every day

**GAD-2 (Anxiety Subscale):**
1. Over the last 2 weeks, how often have you been bothered by feeling nervous, anxious, or on edge?
2. Over the last 2 weeks, how often have you been bothered by not being able to stop or control worrying?

**PHQ-2 (Depression Subscale):**
3. Over the last 2 weeks, how often have you been bothered by little interest or pleasure in doing things?
4. Over the last 2 weeks, how often have you been bothered by feeling down, depressed, or hopeless?

### Scoring
- **GAD-2 Anxiety Score** = Sum of items 1 and 2 (range: 0–6)
- **PHQ-2 Depression Score** = Sum of items 3 and 4 (range: 0–6)
- **PHQ-4 Total Score** = Sum of all 4 items (range: 0–12)

### Interpretation
**Subscale Screening Cutoffs:**
- Score ≥ 3 on PHQ-2 → Positive depression screen → Follow up with PHQ-9 or mental health referral
- Score ≥ 3 on GAD-2 → Positive anxiety screen → Follow up with GAD-7 or mental health referral

**Overall Distress Categories (PHQ-4 Total):**
- 0–2: None
- 3–5: Mild
- 6–8: Moderate
- 9–12: Severe

## How to Run
bash
python "Patient Health Questionnaire-4 (PHQ-4)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Kroenke K, Spitzer RL, Williams JBW, Löwe B. An ultra-brief screening scale for anxiety and depression: the PHQ-4. Psychosomatics. 2009;50(6):613-621.
2. Löwe B, Wahl I, Rose M, et al. A 4-item measure of depression and anxiety: validation and standardization of the Patient Health Questionnaire-4 (PHQ-4) in the general population. J Affect Disord. 2010;122(1-2):86-95.