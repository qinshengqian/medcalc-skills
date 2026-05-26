---
name: Predicting Risk of Cardiovascular Disease EVENTs (PREVENT)
description: Estimates 10-year and 30-year risk of cardiovascular disease (CVD) and CVD subtypes in patients aged 30-79 without known CVD. Developed by the American Heart Association as an update to the Pooled Cohort Equations.
inputs:
  - name: age
    type: integer
    description: Patient age in years (30-79)
  - name: sex
    type: string
    description: Biological sex (Male/Female)
  - name: total_cholesterol
    type: float
    description: Total cholesterol in mg/dL
  - name: hdl_cholesterol
    type: float
    description: HDL cholesterol in mg/dL
  - name: systolic_bp
    type: float
    description: Systolic blood pressure in mmHg
  - name: diabetes
    type: boolean
    description: Whether the patient has diabetes
  - name: current_smoker
    type: boolean
    description: Whether the patient is a current smoker
  - name: e_gfr
    type: float
    description: Estimated GFR in mL/min/1.73 m2
  - name: bmi
    type: float
    description: Body mass index in kg/m2
  - name: on_antihypertensive
    type: boolean
    description: Whether the patient is on antihypertensive medication
  - name: on_statins
    type: boolean
    description: Whether the patient is on statin therapy
outputs:
  - name: ten_year_cvd_risk
    type: float
    description: Estimated 10-year risk of total CVD as a percentage
  - name: thirty_year_cvd_risk
    type: float
    description: Estimated 30-year risk of total CVD as a percentage
  - name: risk_category
    type: string
    description: Risk category based on AHA interpretation (Low/Borderline/Intermediate/High)
---

# Predicting Risk of Cardiovascular Disease EVENTs (PREVENT)

## Description
The PREVENT equations were developed by the American Heart Association in 2023 as an update to the Pooled Cohort Equations (PCE). They estimate 10-year and 30-year risk of total cardiovascular disease (CVD) and its subtypes (ASCVD, heart failure, coronary heart disease, and stroke) in adults aged 30-79 without known CVD.

Key improvements over prior models include:
- Inclusion of BMI as a predictor
- Expanded age range (30-79 years)
- Removal of race as a predictor
- Optional cardiovascular-kidney-metabolic (CKM) variables (uACR, HbA1c, SDI)
- Risk estimates for total CVD and subtypes

## Clinical Use Case
Used for primary prevention cardiovascular risk assessment in adults aged 30-79 without known atherosclerotic cardiovascular disease. Helps guide discussions about intensity of lifestyle counseling and therapeutic interventions.

## Calculation Steps
1. Collect patient demographics (age, sex)
2. Obtain vital signs (systolic blood pressure, BMI)
3. Review laboratory results (total cholesterol, HDL cholesterol, eGFR, HbA1c if available)
4. Assess clinical history (diabetes status, smoking status, antihypertensive use, statin use)
5. Apply the PREVENT risk equations using the appropriate sex-specific model
6. Report 10-year and 30-year CVD risk estimates
7. Classify risk using AHA interpretation categories

## Interpretation
AHA interpretation of 10-year CVD risk:
- Low risk: <5%
- Borderline risk: 5% to 7.4%
- Intermediate risk: 7.5% to 19.9%
- High risk: ≥20%

As predicted risk increases, intensity of lifestyle counseling and therapeutic intervention should also be increased.

## How to Run
bash
python "Predicting Risk of Cardiovascular Disease EVENTs (PREVENT)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Khan SS, Coresh J, Engel SM, et al. Development and Validation of the American Heart Association Predicting Risk of CVD EVENTs (PREVENT) Equations. Circulation. 2024;149(8):e430-e452. doi:10.1161/CIRCULATIONAHA.123.067626
- American Heart Association PREVENT Calculator: https://professional.heart.org/en/guidelines-and-statements/prevent-calculator