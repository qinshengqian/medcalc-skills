---
name: Due Date by Ultrasound
description: Calculate estimated due date (EDD) and current gestational age based on first-trimester dating ultrasound measurements
inputs:
  - name: patient_id
    type: string
    description: Patient identifier to look up ultrasound records and visit dates
outputs:
  - name: ultrasound_date
    type: string
    description: Date of the dating ultrasound
  - name: gestational_age_at_ultrasound_weeks
    type: integer
    description: Gestational age at ultrasound in weeks
  - name: gestational_age_at_ultrasound_days
    type: integer
    description: Gestational age at ultrasound in remaining days
  - name: estimated_due_date
    type: string
    description: Calculated estimated due date (EDD)
  - name: reference_date
    type: string
    description: The reference date used for current gestational age calculation (typically admission/encounter date)
  - name: current_gestational_age_weeks
    type: integer
    description: Current gestational age in weeks
  - name: current_gestational_age_days
    type: integer
    description: Current gestational age in remaining days
---

# Due Date by Ultrasound

## Description
This calculator determines the estimated due date (EDD) and current gestational age based on a first-trimester dating ultrasound. First-trimester ultrasound dating (performed at ≤ 13 6/7 weeks) is the most accurate method for establishing gestational age and is considered the gold standard by ACOG when the discrepancy between ultrasound and LMP-based dating exceeds a defined threshold.

## Clinical Use Case
Used when a pregnant patient has had a first-trimester dating ultrasound and the clinician needs to:
- Confirm the estimated due date
- Determine current gestational age for clinical decision-making (e.g., timing of delivery, preeclampsia management, VBAC candidacy)

## Calculation Steps
1. Retrieve the dating ultrasound record from the EHR (examination_report table)
2. Extract the gestational age at the time of ultrasound (weeks and days)
3. Calculate the EDD: Ultrasound date + (280 days - gestational age in days at ultrasound)
   - Alternatively: EDD = Ultrasound date + (40 weeks - GA at ultrasound)
4. Determine the reference date (current encounter/admission date)
5. Calculate current gestational age: GA at ultrasound + (reference date - ultrasound date) in days
   - Convert total days to weeks and days format

## Interpretation
- First-trimester ultrasound dating is accurate to within ±5-7 days
- EDD established by first-trimester ultrasound is considered the most reliable and should not be changed by subsequent scans
- Gestational age is expressed in completed weeks and days (e.g., 37 weeks 2 days means the patient is in their 38th week)
- Term pregnancy: 37 0/7 to 42 0/7 weeks
- Early term: 37 0/7 to 38 6/7 weeks
- Full term: 39 0/7 to 40 6/7 weeks

## How to Run
bash
python Due\ Date\ by\ Ultrasound/scripts/main.py --patient_id <PATIENT_ID>


## References
- ACOG Committee Opinion No. 700: Methods for Estimating the Due Date. Obstet Gynecol. 2017;129(5):e150-e154.
- ACOG Practice Bulletin No. 175: Ultrasound in Pregnancy. Obstet Gynecol. 2016;128(6):e241-e256.