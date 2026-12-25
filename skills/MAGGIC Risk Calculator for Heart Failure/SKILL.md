---
name: MAGGIC Risk Calculator for Heart Failure
description: Estimates 1- and 3-year mortality in patients with heart failure using 13 clinical variables including age, ejection fraction, systolic blood pressure, BMI, creatinine, NYHA class, and comorbidities.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: total_points
    type: float
    description: Total MAGGIC risk score points
  - name: mortality_1yr
    type: float
    description: Estimated 1-year mortality risk (%)
  - name: mortality_3yr
    type: float
    description: Estimated 3-year mortality risk (%)
---

# MAGGIC Risk Calculator for Heart Failure

## Description
The MAGGIC (Meta-Analysis Global Group in Chronic Heart Failure) Risk Calculator estimates 1- and 3-year mortality in patients with heart failure. It was derived from individual patient data on 39,372 patients from 30 cohort studies and validated in 5 external cohorts.

## Clinical Use Case
Use this calculator to:
- Estimate long-term prognosis in patients with established heart failure
- Guide discussions about goals of care and advanced therapy referral
- Inform decisions about device therapy (ICD, CRT) and transplant/VAD evaluation
- Risk-stratify patients for follow-up intensity and monitoring

## Calculation Steps

### Step 1: Gather Required Variables
1. **Age** (years) — from patient_information or visit_inpatient
2. **Ejection Fraction** (%) — from examination_report (echocardiography)
3. **Systolic Blood Pressure** (mmHg) — from vital_signs
4. **BMI** (kg/m²) — calculated from vital_signs height/weight; default to 25 if unavailable
5. **Creatinine** (mg/dL) — from laboratory_result
6. **NYHA Class** (I-IV) — from clinical documentation/admission notes
7. **Gender** (Male/Female) — from patient_information
8. **Current Smoker** (Yes/No) — from social history in admission_record
9. **Diabetes** (Yes/No) — from diagnostic_record
10. **COPD** (Yes/No) — from diagnostic_record
11. **HF diagnosed ≥18 months ago** (Yes/No) — from clinical history
12. **Beta-blocker use** (Yes/No) — from order_inpatient
13. **ACEi/ARB use** (Yes/No) — from order_inpatient (includes ARNI)

### Step 2: Calculate Points
- **Age**: +1 point per year of age
- **Ejection Fraction**: +(100 - EF) points
- **SBP**: +(110 - SBP) points if SBP ≤ 110; 0 if SBP > 110
- **BMI**: +6 if BMI < 20; +3 if 20 ≤ BMI < 25; +0 if BMI ≥ 25
- **Creatinine**: +(creatinine × 10) points
- **NYHA Class**: Class I = 0; Class II = +2; Class III = +6; Class IV = +8
- **Male gender**: +1
- **Current smoker**: +1
- **Diabetes**: +3
- **COPD**: +2
- **HF diagnosed ≥18 months ago**: +2
- **No beta-blocker**: +3
- **No ACEi/ARB**: +1

### Step 3: Compute Mortality Estimates
- Linear predictor: LP = Total Points / 10
- 1-year survival: S₁ = 0.647^(exp(LP / 43.7))
- 3-year survival: S₃ = 0.279^(exp(LP / 43.7))
- Mortality = 1 - Survival (expressed as percentage)

## Interpretation
- Higher scores indicate worse prognosis
- 1-year mortality >30% suggests high-risk patient warranting aggressive management and consideration of advanced therapies
- 3-year mortality >50% should prompt discussions about goals of care, transplant evaluation, or mechanical circulatory support
- This score complements but does not replace clinical judgment

## How to Run
bash
python "MAGGIC Risk Calculator for Heart Failure/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Pocock SJ, et al. Predicting survival in heart failure: a risk score based on 39,372 patients from 30 studies. Eur Heart J. 2013;34(19):1404-1413.
2. Sartipy U, et al. Predicting survival in heart failure: validation of the MAGGIC heart failure risk score in 51,043 patients from the Swedish Heart Failure Registry. Eur J Heart Fail. 2014;16(2):173-179.
3. MDCalc MAGGIC Risk Calculator: https://www.mdcalc.com/calc/3803/maggic-risk-calculator-heart-failure
