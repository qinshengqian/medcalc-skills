---
name: Edmonton Frail Scale
description: A multi-domain frailty screening tool assessing 9 domains across 11 items in older adults, yielding a score from 0-17 to classify frailty severity.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: total_score
    type: integer
    description: Total Edmonton Frail Scale score (0-17)
  - name: frailty_category
    type: string
    description: Frailty classification (Not Frail, Apparently Vulnerable, Mild Frailty, Moderate Frailty, Severe Frailty)
  - name: domain_scores
    type: object
    description: Individual domain scores with clinical rationale
---

# Edmonton Frail Scale

## Description
The Edmonton Frail Scale (EFS) is a valid and reliable multidimensional frailty assessment instrument designed for use by clinicians who are not specialists in geriatric care. It assesses 9 frailty domains across 11 items, including cognition (clock drawing test), general health status (hospital admissions and self-rated health), functional independence (IADLs), social support, medication use (polypharmacy and adherence), nutrition, mood, continence, and functional performance (timed get up and go test). The total score ranges from 0 to 17, with higher scores indicating greater frailty.

## Clinical Use Case
The EFS is used to screen for frailty in older adults in clinical settings, particularly before making treatment decisions such as disease-modifying therapy vs. supportive care in oncology/hematology. It is recommended as a second-step assessment after an initial screening tool (e.g., G8 Geriatric Screening Tool) flags vulnerability, to systematically quantify the degree of frailty and identify which specific domains need targeted intervention.

## Calculation Steps

### Domain 1: Cognition (Clock Drawing Test)
Ask the patient to place numbers on a pre-drawn circle to make a clock, then place hands at "ten after eleven."
- 0 points: No errors
- 1 point: Minor spacing errors
- 2 points: Other errors (major)

### Domain 2: General Health Status (2 items)
**2a. Hospital admissions in past year:**
- 0 points: 0 admissions
- 1 point: 1 admission
- 2 points: ≥2 admissions

**2b. Self-rated health:**
- 0 points: Excellent/Very Good/Good
- 1 point: Fair
- 2 points: Poor

### Domain 3: Functional Independence (IADLs)
Number of IADLs requiring help (meal preparation, shopping, transportation, telephone, housekeeping, laundry, managing money, taking medications):
- 0 points: 0-1 IADLs
- 1 point: 2-4 IADLs
- 2 points: 5-8 IADLs

### Domain 4: Social Support
"When you need help, can you count on someone who is willing and able to meet your needs?"
- 0 points: Always
- 1 point: Sometimes
- 2 points: Never

### Domain 5: Medication Use (2 items)
**5a. Polypharmacy (≥5 prescription medications):**
- 0 points: No
- 1 point: Yes

**5b. Medication adherence (forgetting to take medications):**
- 0 points: No
- 1 point: Yes

### Domain 6: Nutrition
"Have you recently lost weight such that your clothing has become looser?"
- 0 points: No
- 1 point: Yes

### Domain 7: Mood
"Do you often feel sad or depressed?"
- 0 points: No
- 1 point: Yes

### Domain 8: Continence
"Do you have a problem with losing control of urine when you don't want to?"
- 0 points: No
- 1 point: Yes

### Domain 9: Functional Performance (Timed Get Up and Go)
Patient sits in chair, stands on command, walks 3 meters at safe/comfortable pace, returns, and sits:
- 0 points: 0-10 seconds
- 1 point: 11-20 seconds
- 2 points: >20 seconds, unwilling, or requires assistance

### Total Score
Sum of all item scores (range: 0-17)

## Interpretation
| Score Range | Frailty Category |
|-------------|-----------------|
| 0-5         | Not Frail       |
| 6-7         | Apparently Vulnerable |
| 8-9         | Mild Frailty    |
| 10-11       | Moderate Frailty|
| 12-17       | Severe Frailty  |

## How to Run
bash
python "Edmonton Frail Scale/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Rolfson DB, Majumdar SR, Tsuyuki RT, Tahir A, Rockwood K. Validity and reliability of the Edmonton Frail Scale. Age and Ageing. 2006;35(5):526-529.
2. Rolfson DB, et al. Edmonton Frail Scale. https://edmontonfrailscale.org/
3. Hilmer SN, et al. The assessment of frailty in older people in acute care. Australas J Ageing. 2009;28(4):182-8.