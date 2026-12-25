---
name: Shortened Modified Fatigue Impact Scale (MFIS)
description: A 5-item self-report questionnaire measuring the impact of fatigue on a patient's daily life, derived from the full 21-item MFIS.
inputs:
  - name: less_alert
    type: integer
    description: Score for "I have been less alert" (0=Never, 1=Rarely, 2=Sometimes, 3=Often, 4=Almost Always)
  - name: limited_away_from_home
    type: integer
    description: Score for "I have been limited in my ability to do things away from home" (0=Never, 1=Rarely, 2=Sometimes, 3=Often, 4=Almost Always)
  - name: trouble_maintaining_physical_effort
    type: integer
    description: Score for "I have had trouble maintaining physical effort for long periods" (0=Never, 1=Rarely, 2=Sometimes, 3=Often, 4=Almost Always)
  - name: less_able_complete_physical_tasks
    type: integer
    description: Score for "I have been less able to complete tasks that require physical effort" (0=Never, 1=Rarely, 2=Sometimes, 3=Often, 4=Almost Always)
  - name: trouble_concentrating
    type: integer
    description: Score for "I have had trouble concentrating" (0=Never, 1=Rarely, 2=Sometimes, 3=Often, 4=Almost Always)
outputs:
  - name: total_score
    type: integer
    description: Total Shortened MFIS score (0-20), where higher scores indicate more severe fatigue impact
---

# Shortened Modified Fatigue Impact Scale (MFIS)

## Description
The Shortened Modified Fatigue Impact Scale (MFIS) is a 5-item self-report questionnaire derived from the full 21-item MFIS. It measures the impact of fatigue on a patient's cognitive, physical, and psychosocial functioning over the past 4 weeks. Each item is scored on a 5-point Likert scale from 0 (Never) to 4 (Almost Always), yielding a total score ranging from 0 to 20. Higher scores indicate more severe fatigue impact on daily life.

The five items correspond to questions 1, 9, 10, 17, and 19 from the full MFIS:
1. I have been less alert.
2. I have been limited in my ability to do things away from home.
3. I have had trouble maintaining physical effort for long periods.
4. I have been less able to complete tasks that require physical effort.
5. I have had trouble concentrating.

## Clinical Use Case
The Shortened MFIS is useful for:
- Rapid screening and longitudinal tracking of fatigue severity
- Assessing fatigue impact in patients with multiple sclerosis, rheumatoid arthritis, systemic lupus erythematosus, and other chronic conditions
- Identifying disproportionate fatigue relative to objective disease activity measures
- Guiding treatment decisions when fatigue is a prominent symptom

## Calculation Steps
1. For each of the 5 items, assign a score based on the patient's response:
   - Never = 0
   - Rarely = 1
   - Sometimes = 2
   - Often = 3
   - Almost Always = 4
2. Sum all 5 item scores to obtain the total Shortened MFIS score (range 0-20)

## Interpretation
- **0-8**: Mild fatigue impact
- **9-13**: Moderate fatigue impact
- **14-20**: Severe fatigue impact

Higher scores indicate greater fatigue-related functional impairment. Scores should be tracked longitudinally to assess treatment response.

## Data Sources
The script searches the following EHR tables for fatigue-related text:
1. **examination_report** (`intact_exam_report`) — structured or narrative fatigue descriptions
2. **admission_record** (`document_content`, `present_illness`, `chief_complaints`) — clinical narrative containing fatigue symptom descriptions

The script uses a two-tier extraction strategy:
1. **Structured parse**: Looks for patterns like `keyword - response_value` (e.g., "less alert - often")
2. **Narrative parse**: Searches for symptom keywords (with regex alternates) and infers frequency from surrounding context qualifiers (e.g., "at times" → Sometimes, "often" → Often). If a symptom is documented but no frequency qualifier is found, defaults to Sometimes (2).

If no mention of a symptom is found in any source, it is scored as 0 (Never).

## How to Run
bash
python "Shortened Modified Fatigue Impact Scale (MFIS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Fisk JD, Ritvo PG, Ross L, Haase DA, Marrie TJ, Schlech WF. Measuring the functional impact of fatigue: initial validation of the fatigue impact scale. Clin Infect Dis. 1994;18(Suppl 1):S79-S83.
- Meca-Lallana V, et al. Psychometric properties of the five-item Modified Fatigue Impact Scale in multiple sclerosis. Qual Life Res. 2019;28:1-8.