---
name: Systematic Coronary Risk Evaluation 2-Diabetes (SCORE2-Diabetes)
description: Predicts 10-year cardiovascular disease risk in patients with type 2 diabetes aged 40-69 without known ASCVD, incorporating diabetes-specific variables (HbA1c, eGFR, age at diabetes onset).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query EHR data
outputs:
  - name: risk_10yr
    type: float
    description: Estimated 10-year CVD risk percentage
  - name: risk_category
    type: string
    description: Risk stratification category (Low to moderate, High, Very high)
  - name: treatment_recommendation
    type: string
    description: Guideline-based treatment recommendation based on risk category
---

# Systematic Coronary Risk Evaluation 2-Diabetes (SCORE2-Diabetes)

## Description
SCORE2-Diabetes is a prediction algorithm developed, calibrated, and validated to estimate 10-year risk of cardiovascular disease (CVD) in individuals with type 2 diabetes mellitus aged 40-69 years without established atherosclerotic cardiovascular disease. It extends the SCORE2 model by incorporating diabetes-specific risk factors including HbA1c, eGFR, and age at diabetes onset.

## Clinical Use Case
Use this score to assess cardiovascular risk in European patients under 70 years of age with type 2 diabetes who do not have known ASCVD. It helps guide intensity of risk factor modification including blood pressure control, lipid management, and consideration of SGLT2 inhibitors or GLP-1 receptor agonists.

## Calculation Steps
1. Extract patient data from EHR: age, sex, smoking status, systolic blood pressure, total cholesterol, HDL cholesterol, HbA1c (mmol/mol), and eGFR.
2. Classify smoking status (current vs. non-smoker; former smokers >5 years are treated as non-smokers).
3. Determine risk region (Low, Moderate, High, Very high) based on geographic classification.
4. Calculate the linear predictor using weighted coefficients for each risk factor.
5. Convert linear predictor to 10-year risk using baseline survival function calibrated for the risk region.
6. Apply risk stratification based on age group and 10-year risk percentage.

### Risk Stratification
**Patients <50 years old:**
- Low to moderate risk: <2.5%
- High risk: 2.5% to <7.5%
- Very high risk: ≥7.5%

**Patients 50-69 years old:**
- Low to moderate risk: <5%
- High risk: 5% to <10%
- Very high risk: ≥10%

## Interpretation
- **Low to moderate risk**: Risk factor treatment plan generally not recommended.
- **High risk**: Risk factor treatment plan should be considered (blood pressure and LDL-C control).
- **Very high risk**: Risk factor treatment plan should be recommended (blood pressure and LDL-C control, along with addition of SGLT2-i or GLP1-RA if not already taking).

## References
- SCORE2-Diabetes working group. "SCORE2-Diabetes: 10-year cardiovascular risk estimation in type 2 diabetes." European Heart Journal (2023).
- 2021 ESC Guidelines on cardiovascular disease prevention in clinical practice.

## How to Run
bash
python "Systematic Coronary Risk Evaluation 2-Diabetes (SCORE2-Diabetes)/scripts/main.py" --patient_id <PATIENT_ID>
