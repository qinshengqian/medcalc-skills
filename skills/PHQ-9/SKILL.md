---
name: PHQ-9 (Patient Health Questionnaire-9)
description: A 9-item self-report measure used to screen for and assess the severity of depression. Each item is scored 0-3 based on frequency over the past 2 weeks, yielding a total score of 0-27.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query clinical data from the EHR database.
outputs:
  - name: phq9_total_score
    type: integer
    description: Total PHQ-9 score (0-27), summing all 9 item scores.
  - name: severity
    type: string
    description: Depression severity category based on total score (Minimal/Mild/Moderate/Moderately Severe/Severe).
---

# PHQ-9 (Patient Health Questionnaire-9)

## Description
The Patient Health Questionnaire-9 (PHQ-9) is a validated, 9-item self-report instrument used to screen for depression and assess its severity. Each of the 9 items corresponds to one of the DSM criteria for major depressive disorder and is scored on a scale from 0 ("Not at all") to 3 ("Nearly every day") based on how often the symptom has bothered the patient over the past 2 weeks.

## Clinical Use Case
The PHQ-9 is indicated when a brief depression screen (e.g., PHQ-2 or PHQ-4) returns a positive result. It provides a comprehensive assessment of depressive symptom severity across all core domains and helps determine the appropriate level of treatment intensity. It is particularly important for structuring assessment of suicidal ideation (Item 9).

## Calculation Steps
1. **Score each of the 9 items** (0 = Not at all, 1 = Several days, 2 = More than half the days, 3 = Nearly every day):
   - Item 1: Little interest or pleasure in doing things (Anhedonia)
   - Item 2: Feeling down, depressed, or hopeless (Depressed mood)
   - Item 3: Trouble falling or staying asleep, or sleeping too much (Sleep disturbance)
   - Item 4: Feeling tired or having little energy (Fatigue)
   - Item 5: Poor appetite or overeating (Appetite changes)
   - Item 6: Feeling bad about yourself — or that you are a failure or have let yourself/family down (Guilt/Worthlessness)
   - Item 7: Trouble concentrating on things (Concentration problems)
   - Item 8: Moving/speaking slowly or being fidgety/restless (Psychomotor changes)
   - Item 9: Thoughts that you would be better off dead or of hurting yourself (Suicidal ideation)
2. **Sum all 9 items** to get the total PHQ-9 score (range 0–27).
3. **Classify severity**:
   - 0–4: Minimal depression
   - 5–9: Mild depression
   - 10–14: Moderate depression
   - 15–19: Moderately severe depression
   - 20–27: Severe depression
4. **Critical item**: Item 9 (suicidal ideation) must be reviewed regardless of total score.

## Data Sources
The calculator queries the following EHR tables:
- `diagnostic_record`: For diagnosis names and codes
- `examination_report`: For detailed clinical findings with frequency modifiers (primary source for scoring)
- `admission_record`: For chief complaints and present illness history

## Scoring Methodology
- **Clause-level frequency matching**: Clinical text is split into clauses (by `;`, `.`, `,`) and frequency modifiers are matched only within the same clause as the symptom keyword.
- **Context-aware negation**: Keywords preceded by negation words ("no", "without", "denies") in close proximity are excluded.
- **Item 9 special handling**: Passive suicidal ideation without plan/intent defaults to score 1.

## Interpretation
- **Minimal (0-4)**: May not require treatment; monitor and reassess.
- **Mild (5-9)**: Watchful waiting; consider psychoeducation and re-evaluation.
- **Moderate (10-14)**: Active treatment indicated (psychotherapy, pharmacotherapy, or both).
- **Moderately Severe (15-19)**: Pharmacotherapy and/or psychotherapy strongly recommended.
- **Severe (20-27)**: Pharmacotherapy plus psychotherapy; consider psychiatric referral.

## References
- Kroenke K, Spitzer RL, Williams JB. The PHQ-9: validity of a brief depression severity measure. J Gen Intern Med. 2001;16(9):606-613.
- American Psychiatric Association. Diagnostic and Statistical Manual of Mental Disorders, 5th Edition (DSM-5).

## How to Run
bash
python PHQ-9/scripts/main.py --patient_id <PATIENT_ID>

