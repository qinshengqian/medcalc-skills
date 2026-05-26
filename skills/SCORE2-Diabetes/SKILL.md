---
name: SCORE2-Diabetes
description: Predicts 10-year cardiovascular disease risk in patients with type 2 diabetes using the Systematic Coronary Risk Evaluation 2-Diabetes algorithm.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: risk_10yr_percent
    type: float
    description: Estimated 10-year CVD risk as a percentage
  - name: risk_category
    type: string
    description: Risk stratification category (Low to moderate, High, or Very high)
---

# Systematic Coronary Risk Evaluation 2-Diabetes (SCORE2-Diabetes)

## Description
SCORE2-Diabetes is a validated algorithm developed, calibrated, and validated to predict 10-year risk of cardiovascular disease (CVD) in individuals with type 2 diabetes. It is endorsed by the European Society of Cardiology (ESC) 2021 Guidelines on cardiovascular disease prevention and the 2023 ESC update for diabetes-specific risk estimation.

## Clinical Use Case
Use this calculator for patients who:
- Have type 2 diabetes mellitus
- Are aged 40-69 years
- Do not have established cardiovascular disease
- Need risk-stratified treatment decisions regarding statin therapy, blood pressure control, and consideration of SGLT2-i or GLP1-RA

## Calculation Steps
1. **Retrieve patient data** from EHR: age, sex, smoking status, systolic blood pressure, total cholesterol, HDL cholesterol, HbA1c (mmol/mol), eGFR, and risk region.
2. **Compute linear predictor** using weighted contributions of each risk factor:
   - Age (per year over 50)
   - Sex (male = additional risk)
   - Systolic blood pressure (per mmHg over 120)
   - Total cholesterol and HDL cholesterol (transformed)
   - HbA1c (per unit above 6.5%)
   - eGFR (reduced below 90 adds risk)
   - Smoking status
   - Risk region (Low, Moderate, High, Very High)
3. **Calculate 10-year risk**: Using baseline survival (S0) and hazard ratio derived from the linear predictor.
4. **Stratify risk** using ESC age-specific thresholds:
   - Age <50: Low-moderate <2.5%, High 2.5-<7.5%, Very high ≥7.5%
   - Age 50-69: Low-moderate <5%, High 5-<10%, Very high ≥10%

## Interpretation
- **Low to moderate risk**: Risk factor treatment plan generally not recommended.
- **High risk**: Risk factor treatment plan should be considered (BP and LDL-C control).
- **Very high risk**: Risk factor treatment plan should be recommended (BP and LDL-C control, plus SGLT2-i or GLP1-RA if not already taking).

## How to Run
bash
python SCORE2-Diabetes/scripts/main.py --patient_id <PATIENT_ID>


## References
1. SCORE2-Diabetes working group. SCORE2-Diabetes: 10-year cardiovascular risk estimation in type 2 diabetes. Eur Heart J. 2023;44(28):2544-2556.
2. ESC Guidelines on cardiovascular disease prevention in clinical practice (2021). Eur Heart J. 2021;42(34):3227-3337.
3. MDCalc: https://www.mdcalc.com/calc/10510/score2-diabetes
