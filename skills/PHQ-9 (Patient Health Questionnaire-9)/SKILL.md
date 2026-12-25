---
name: PHQ-9 (Patient Health Questionnaire-9)
description: A 9-item self-report measure to screen for, diagnose, and assess the severity of depression. Each item is scored 0-3 based on symptom frequency over the past 2 weeks, yielding a total score of 0-27.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database
outputs:
  - name: phq9_items
    type: object
    description: Individual scores for each of the 9 PHQ-9 items (0-3 each)
  - name: phq9_total
    type: integer
    description: Total PHQ-9 score (0-27)
  - name: severity
    type: string
    description: Depression severity category based on total score
  - name: functional_impairment
    type: string
    description: Assessment of functional impact from clinical notes
---

# PHQ-9 (Patient Health Questionnaire-9)

## Description
The Patient Health Questionnaire-9 (PHQ-9) is a validated 9-item instrument for screening, diagnosing, and measuring the severity of depression. It corresponds directly to the 9 DSM criteria for major depressive disorder. Each item is rated on a 4-point Likert scale from 0 ("Not at all") to 3 ("Nearly every day") based on the past 2 weeks.

## Clinical Use Case
The PHQ-9 is used when a brief screen (e.g., PHQ-2 or PHQ-4) has returned positive for depressive symptoms, and a clinician needs a fuller assessment of depression severity across all core domains. It is appropriate for:
- Quantifying depression severity
- Tracking treatment response over time
- Determining appropriate level of treatment intensity
- Identifying the most problematic symptom domains

## Calculation Steps

### Item Scoring (each scored 0-3)
| Score | Frequency              |
|-------|------------------------|
| 0     | Not at all             |
| 1     | Several days           |
| 2     | More than half the days|
| 3     | Nearly every day       |

### The 9 Items
1. Little interest or pleasure in doing things (Anhedonia)
2. Feeling down, depressed, or hopeless (Depressed mood)
3. Trouble falling or staying asleep, or sleeping too much (Sleep disturbance)
4. Feeling tired or having little energy (Fatigue)
5. Poor appetite or overeating (Appetite change)
6. Feeling bad about yourself — or that you are a failure or have let yourself or your family down (Guilt/Worthlessness)
7. Trouble concentrating on things, such as reading the newspaper or watching television (Concentration)
8. Moving or speaking so slowly that other people could have noticed? Or the opposite — being so fidgety or restless that you have been moving around a lot more than usual (Psychomotor change)
9. Thoughts that you would be better off dead or of hurting yourself in some way (Suicidal ideation)

### Severity Interpretation
| Total Score | Severity         |
|-------------|------------------|
| 0-4         | Minimal          |
| 5-9         | Mild             |
| 10-14       | Moderate         |
| 15-19       | Moderately Severe|
| 20-27       | Severe           |

### Additional Clinical Considerations
- Item 9 (suicidal ideation) should ALWAYS be reviewed regardless of total score; any score > 0 warrants clinical follow-up
- Functional impairment assessment is critical for treatment planning
- For a provisional diagnosis of major depression, ≥5 items must be scored ≥2 (including item 1 and/or item 2)

## Interpretation
- **Minimal (0-4)**: May not require active treatment; monitoring recommended
- **Mild (5-9)**: Watchful waiting; consider re-evaluation; may benefit from psychoeducation or brief intervention
- **Moderate (10-14)**: Active treatment recommended (pharmacotherapy and/or psychotherapy)
- **Moderately Severe (15-19)**: Pharmacotherapy and/or psychotherapy strongly recommended
- **Severe (20-27)**: Pharmacotherapy and psychotherapy recommended; consider psychiatric referral; assess safety

## References
- Kroenke K, Spitzer RL, Williams JB. The PHQ-9: validity of a brief depression severity measure. J Gen Intern Med. 2001;16(9):606-613.
- Levis B, Benedetti A, Thombs BD, et al. Accuracy of Patient Health Questionnaire-9 (PHQ-9) for screening to detect major depression: individual participant data meta-analysis. BMJ. 2019;365:l1476.

## How to Run
bash
python PHQ-9 (Patient Health Questionnaire-9)/scripts/main.py --patient_id <PATIENT_ID>
