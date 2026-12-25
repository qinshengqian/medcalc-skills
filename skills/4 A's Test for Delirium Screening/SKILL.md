---
name: 4 A's Test for Delirium Screening
description: Screens for delirium in older hospitalized patients using alertness, cognition (AMT4), attention, and acute change criteria
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
outputs:
  - name: alertness_score
    type: integer
    description: Score for alertness (0=normal/mild sleepiness, 4=clearly abnormal)
  - name: amt4_score
    type: integer
    description: Score for AMT4 cognition test (0=no mistakes, 1=1 mistake, 2=≥2 mistakes or untestable)
  - name: attention_score
    type: integer
    description: Score for attention test (0=≥7 months correctly, 1=<7 months or refuses, 2=untestable)
  - name: acute_change_score
    type: integer
    description: Score for acute change or fluctuating course (0=no, 4=yes)
  - name: total_score
    type: integer
    description: Total 4AT score (0-12)
  - name: interpretation
    type: string
    description: Clinical interpretation of the 4AT score
---

# 4 A's Test for Delirium Screening

## Description
The 4 A's Test (4AT) is a rapid screening tool for delirium designed for routine clinical use. It assesses four domains: Alertness, Abbreviated Mental Test 4 (AMT4), Attention, and Acute change or fluctuating course. It takes less than 2 minutes to administer and does not require special training.

## Clinical Use Case
The 4AT is used to screen for delirium in older hospitalized patients. It is particularly useful in emergency departments, medical wards, and surgical wards where delirium is common but often missed. It helps distinguish delirium from baseline cognitive impairment and can be used for serial monitoring.

## Calculation Steps

### 1. Alertness (0 or 4 points)
Observe the patient's level of alertness. May ask the patient to state their name and address to help with rating.
- **0 points**: Normal alertness, OR mild sleepiness for <10 seconds after waking, then normal
- **4 points**: Clearly abnormal (e.g., drowsy, lethargic, stuporous, or difficult to arouse)

### 2. AMT4 - Abbreviated Mental Test 4 (0, 1, or 2 points)
Ask the patient:
- Their age
- Their date of birth
- The name of the place (hospital or building) they are in
- The current year
- **0 points**: No mistakes
- **1 point**: 1 mistake
- **2 points**: ≥2 mistakes OR untestable (cannot complete due to drowsiness, inattention, etc.)

### 3. Attention (0, 1, or 2 points)
Instruct the patient to list the months of the year in reverse order, starting at December.
- **0 points**: Lists ≥7 months correctly
- **1 point**: Starts but lists <7 months, or refuses to start
- **2 points**: Untestable (cannot start because unwell, drowsy, inattentive)

### 4. Acute Change or Fluctuating Course (0 or 4 points)
Is there evidence of significant change or fluctuation in mental status within the last 2 weeks that is still persisting in the last 24 hours?
- **0 points**: No
- **4 points**: Yes

### Total Score
Sum all four component scores (range: 0-12).

## Interpretation
- **0 points**: Delirium or severe cognitive impairment unlikely. Note that delirium is still possible if "acute change or fluctuating course" is questionable.
- **1-3 points**: Suggests cognitive impairment; more detailed cognitive testing and informant history-taking are required.
- **≥4 points**: Suggests delirium. Arrange urgent medical review and further cognitive assessment. Identify and treat underlying cause.

## References
- MacLullich AMJ, et al. The 4AT: a rapid screening tool for delirium. www.the4at.com
- Shenkin SD, et al. New tests for delirium screening: a systematic review. Br J Psychiatry. 2019
- Bellelli G, et al. Validation of the 4AT, a new instrument for rapid delirium screening. Ann Intern Med. 2014

## How to Run
bash
python "4 A's Test for Delirium Screening/scripts/main.py" --patient_id <PATIENT_ID>
