---
name: GAD-7 (General Anxiety Disorder-7)
description: Measures severity of anxiety using the 7-item Generalized Anxiety Disorder scale
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: gad7_score
    type: integer
    description: Total GAD-7 score (0-21)
  - name: severity
    type: string
    description: Anxiety severity category (Minimal/Mild/Moderate/Severe)
---

# GAD-7 (General Anxiety Disorder-7)

## Description
The GAD-7 is a 7-item self-administered questionnaire designed to screen for and measure the severity of generalized anxiety disorder. Each item is scored on a 4-point Likert scale (0-3) based on symptom frequency over the past 2 weeks, yielding a total score range of 0-21.

## Clinical Use Case
Use the GAD-7 when a patient screens positive for anxiety on an ultra-brief screen (e.g., GAD-2 or PHQ-4 anxiety subscale ≥3) and a quantitative measure of anxiety severity is needed to guide treatment decisions. It is the recommended next step after a positive PHQ-4 anxiety subscale.

## Calculation Steps
1. Query the EHR for the patient's behavioral health assessment data (examination_report table).
2. Map documented anxiety symptom descriptions to each of the 7 GAD-7 items:
   - Item 1: Feeling nervous, anxious, or on edge
   - Item 2: Not being able to stop or control worrying
   - Item 3: Worrying too much about different things
   - Item 4: Trouble relaxing
   - Item 5: Being so restless that it's hard to sit still
   - Item 6: Becoming easily annoyed or irritable
   - Item 7: Feeling afraid as if something awful might happen
3. Assign scores based on symptom frequency:
   - Not at all = 0
   - Several days = 1
   - More than half the days = 2
   - Nearly every day = 3
4. Sum all 7 item scores to obtain the total GAD-7 score (0-21).
5. Classify severity:
   - 0-4: Minimal anxiety
   - 5-9: Mild anxiety
   - 10-14: Moderate anxiety
   - 15-21: Severe anxiety

## Interpretation
- **Minimal (0-4):** No anxiety disorder; routine monitoring.
- **Mild (5-9):** Monitor; reassess if persistent.
- **Moderate (10-14):** Possible clinically significant condition; further assessment and/or referral to mental health professional recommended.
- **Severe (15-21):** Active treatment probably warranted; referral strongly recommended.
- Scores ≥10 warrant further clinical evaluation including diagnostic interview and mental status examination.

## References
- Spitzer RL, Kroenke K, Williams JBW, Löwe B. A brief measure for assessing generalized anxiety disorder: the GAD-7. Arch Intern Med. 2006;166(10):1092-1097.
- Kroenke K, Spitzer RL, Williams JBW, Monahan PO, Löwe B. Anxiety disorders in primary care: prevalence, impairment, comorbidity, and detection. Ann Intern Med. 2007;146(5):317-325.

## How to Run
bash
python "GAD-7 (General Anxiety Disorder-7)/scripts/main.py" --patient_id <PATIENT_ID>
