---
name: Patient Health Questionnaire-4 (PHQ-4)
description: Ultra-brief screening tool for anxiety and depression combining PHQ-2 (depression) and GAD-2 (anxiety) subscales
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
  - name: phq2_positive
    type: boolean
    description: Whether depression screen is positive (score >= 3)
  - name: gad2_positive
    type: boolean
    description: Whether anxiety screen is positive (score >= 3)
  - name: distress_severity
    type: string
    description: Overall distress severity category (None/Mild/Moderate/Severe)
---

# Patient Health Questionnaire-4 (PHQ-4)

## Description
The PHQ-4 is an ultra-brief self-report screening tool that simultaneously screens for both depression and anxiety. It combines the PHQ-2 (2-item depression subscale) and GAD-2 (2-item anxiety subscale) into a single 4-item questionnaire. Each item is scored on a 4-point Likert scale (0 = Not at all, 1 = Several days, 2 = More than half the days, 3 = Nearly every day).

## Clinical Use Case
The PHQ-4 is ideal for busy clinical settings where rapid dual screening for depression and anxiety is needed. It is particularly useful in primary care, behavioral health intake, and any visit where mood and anxiety symptoms may be present but time is limited. A positive screen on either subscale (score ≥ 3) warrants further evaluation with the full PHQ-9 (depression) or GAD-7 (anxiety).

## Calculation Steps
1. **Retrieve patient clinical data** from the EHR (diagnoses, examination reports, clinical notes).
2. **Score the 4 PHQ-4 items** based on symptom frequency over the past 2 weeks:
   - **GAD-2 (Anxiety subscale):**
     - Q1: Feeling nervous, anxious, or on edge (0-3)
     - Q2: Not being able to stop or control worrying (0-3)
   - **PHQ-2 (Depression subscale):**
     - Q3: Little interest or pleasure in doing things (0-3)
     - Q4: Feeling down, depressed, or hopeless (0-3)
3. **Calculate subscale scores:**
   - PHQ-2 Depression Score = Q3 + Q4 (range 0-6)
   - GAD-2 Anxiety Score = Q1 + Q2 (range 0-6)
4. **Calculate total score:** PHQ-4 Total = PHQ-2 + GAD-2 (range 0-12)
5. **Determine positive screens:** Score ≥ 3 on either subscale indicates a positive screen
6. **Classify distress severity:**
   - 0-2: None
   - 3-5: Mild
   - 6-8: Moderate
   - 9-12: Severe

## Interpretation
- **PHQ-2 ≥ 3 (Positive Depression Screen):** Further evaluation with PHQ-9 or mental health referral recommended
- **GAD-2 ≥ 3 (Positive Anxiety Screen):** Further evaluation with GAD-7 or mental health referral recommended
- **Both subscales positive:** Suggests comorbid depression and anxiety; both conditions warrant full assessment
- **PHQ-4 Total Score severity:** Indicates overall psychological distress burden but is not diagnostic

**Important:** The PHQ-4 is a screening tool, not a diagnostic instrument. Positive screens require clinical confirmation. Patients with passive suicidal ideation require safety assessment regardless of PHQ-4 score.

## References
- Kroenke K, Spitzer RL, Williams JBW, Löwe B. An ultra-brief screening scale for anxiety and depression: the PHQ-4. Psychosomatics. 2009;50(6):613-21.
- Löwe B, Wahl I, Rose M, et al. A 4-item measure of depression and anxiety: validation and standardization of the PHQ-4 in the general population. J Affect Disord. 2010;122(1-2):86-95.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


Example:
bash
python scripts/main.py --patient_id P000834_ca0ef19b
