---
name: CART (Cardiac Arrest Risk Triage) Score
description: Predicts risk of in-hospital cardiac arrest based on vital signs and age.
inputs:
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: diastolic_bp
    type: integer
    description: Diastolic blood pressure in mmHg
  - name: age
    type: integer
    description: Patient age in years
outputs:
  - name: cart_score
    type: integer
    description: Total CART score (sum of all component points)
  - name: risk_category
    type: string
    description: Risk stratification based on score
---

# CART (Cardiac Arrest Risk Triage) Score

## Description
The Cardiac Arrest Risk Triage (CART) Score, developed by Churpek and Edelson, is a physiological track-and-trigger system designed to predict the risk of in-hospital cardiac arrest in hospitalized adult patients. Unlike other early warning scores, the CART score was derived using statistical methods to weight vital sign abnormalities according to their actual association with cardiac arrest.

## Clinical Use Case
- Used in hospitalized adult patients to assess risk of cardiac arrest
- Guides escalation of care and monitoring intensity
- Particularly useful in ICU and step-down unit settings
- Helps clinical teams prepare for potential rapid deterioration

## Calculation Steps

### Respiratory Rate (breaths/min)
- <21: 0 points
- 21-23: +8 points
- 24-25: +12 points
- 26-29: +15 points
- >29: +22 points

### Heart Rate (beats/min)
- <110: 0 points
- 110-139: +4 points
- >139: +13 points

### Diastolic Blood Pressure (mmHg)
- >49: 0 points
- 40-49: +4 points
- 35-39: +6 points
- <35: +13 points

### Age (years)
- <55: 0 points
- 55-69: +4 points
- >69: +9 points

**Total CART Score** = Sum of all component points

## Interpretation
- Higher scores indicate greater risk of in-hospital cardiac arrest
- Patients with high CART Scores may benefit from escalation of care
- The score should be used in conjunction with clinical judgment
- A score of ≥9 has been suggested as a threshold for heightened concern
- Very high scores (≥20) indicate critically elevated risk requiring immediate attention

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's vital signs (respiratory rate, heart rate, diastolic BP) and age
2. Apply the CART scoring rules to each parameter
3. Sum the component scores to produce the total CART score
4. Output the score with component breakdown

## References
- Churpek MM, Yuen TC, Winslow C, et al. Multicenter comparison of machine learning methods and conventional regression for predicting clinical deterioration on the wards. Crit Care Med. 2016;44(2):368-374.
- Churpek MM, Yuen TC, Park SY, et al. Derivation of a cardiac arrest risk triage score for hospitalized adults. Circulation. 2012;125(22):2681-2689.
- MDCalc: https://www.mdcalc.com/calc/10029/cart-cardiac-arrest-risk-triage-score