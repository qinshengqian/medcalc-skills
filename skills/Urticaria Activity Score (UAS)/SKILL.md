---
name: Urticaria Activity Score (UAS)
description: Stratifies severity of urticaria based on daily wheal count and pruritus intensity.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database
outputs:
  - name: wheal_score
    type: integer
    description: Score from 0-3 based on wheal count in 24 hours (0=None, 1=<20, 2=20-50, 3=>50 or confluent)
  - name: pruritus_score
    type: integer
    description: Score from 0-3 based on itch severity (0=None, 1=Mild, 2=Moderate, 3=Intense)
  - name: daily_uas
    type: integer
    description: Sum of wheal score and pruritus score (range 0-6)
  - name: severity
    type: string
    description: Qualitative severity classification based on daily UAS score
---

# Urticaria Activity Score (UAS)

## Description
The Urticaria Activity Score (UAS) is a validated patient-reported outcome measure that stratifies the severity of urticaria based on two key symptoms: the number of wheals (hives) and the intensity of pruritus (itch) over a 24-hour period. The daily UAS ranges from 0 to 6, with higher scores indicating more severe disease.

The UAS7 is an extension that sums daily UAS scores over 7 consecutive days (range 0-42), providing a more comprehensive assessment of disease burden.

## Clinical Use Case
- Assessment of chronic spontaneous urticaria (CSU) disease activity
- Monitoring response to treatment (antihistamines, biologics such as omalizumab)
- Determining whether current therapy is sufficient or escalation is warranted
- Documenting scores over time to track disease progression or remission

## Calculation Steps

### Step 1: Assess Wheal Count (over past 24 hours)
- 0 points: None
- 1 point: Mild (<20 wheals/24 hrs)
- 2 points: Moderate (20-50 wheals/24 hrs)
- 3 points: Intense (>50 wheals/24 hrs or large confluent areas of wheals)

### Step 2: Assess Pruritus Severity (over past 24 hours)
- 0 points: None
- 1 point: Mild (present but not annoying or troublesome)
- 2 points: Moderate (troublesome but does not interfere with normal daily activity or sleep)
- 3 points: Intense (severe, interferes with normal daily activity or sleep)

### Step 3: Calculate Daily UAS
- Daily UAS = Wheal Score + Pruritus Score (range 0-6)

### Step 4: Severity Classification
- UAS 0: Urticaria-free
- UAS 1-2: Mild urticaria
- UAS 3-4: Moderate urticaria
- UAS 5-6: Severe urticaria

### Optional: UAS7
- Sum of 7 consecutive daily UAS scores (range 0-42)
- UAS7 ≥16 generally indicates moderate-to-severe disease activity
- A cutoff of 11 points showed sensitivity and specificity of 74% and 86% for change in score (Hawro 2018)

## Interpretation
- A daily UAS of 5-6 indicates severe urticaria warranting treatment escalation consideration
- A daily UAS of 3-4 suggests moderate activity; current therapy may need optimization
- A daily UAS of 1-2 suggests mild disease; continue current management
- A daily UAS of 0 indicates well-controlled or inactive urticaria

## How to Run
bash
python "Urticaria Activity Score (UAS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Młynek A, Zalewska-Janowska A, Martus P, et al. How to assess disease activity in patients with chronic urticaria? Allergy. 2008;63(6):777-780.
- Hawro T, Ohanyan T, Schoepke N, et al. Comparison and interpretability of the available urticaria activity scores. Allergy. 2018;73(4):886-890.
- Zuberbier T, Aberer W, Asero R, et al. The EAACI/GA²LEN/EDF/WAO Guideline for the definition, classification, diagnosis and management of urticaria. Allergy. 2018;73(7):1393-1414.