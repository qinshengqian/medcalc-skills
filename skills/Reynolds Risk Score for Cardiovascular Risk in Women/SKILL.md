---
name: Reynolds Risk Score for Cardiovascular Risk in Women
description: Estimates 10-year cardiovascular risk in women over age 45 years using traditional risk factors plus hs-CRP and family history of premature MI
inputs:
  - name: age
    type: integer
    description: Age in years (must be >45)
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mm Hg
  - name: diabetes
    type: boolean
    description: Whether the patient has diabetes mellitus
  - name: smoker
    type: boolean
    description: Whether the patient is a current smoker
  - name: hdl_cholesterol
    type: float
    description: HDL cholesterol in mg/dL
  - name: total_cholesterol
    type: float
    description: Total cholesterol in mg/dL
  - name: hs_crp
    type: float
    description: High-sensitivity C-reactive protein in mg/L
  - name: family_history_mi
    type: boolean
    description: Whether a parent had myocardial infarction before age 60
  - name: treated_bp
    type: boolean
    description: Whether the patient is on antihypertensive treatment
outputs:
  - name: reynolds_risk_score
    type: float
    description: 10-year cardiovascular risk estimate as a percentage
---

# Reynolds Risk Score for Cardiovascular Risk in Women

## Description
The Reynolds Risk Score is a validated cardiovascular risk prediction model specifically developed for women. Unlike traditional risk scores (e.g., Framingham), it incorporates two additional predictors: high-sensitivity C-reactive protein (hs-CRP) and family history of premature myocardial infarction (parent with MI before age 60). This allows for more accurate risk stratification and potential reclassification of women who may be misclassified by standard models.

## Clinical Use Case
- Estimating 10-year cardiovascular risk in women aged ≥45 years without prior cardiovascular disease
- Risk reclassification when hs-CRP and family history data are available
- Guiding decisions about statin therapy initiation and intensity in women
- Particularly useful when traditional risk models may underestimate or overestimate risk in women

## Calculation Steps
1. Collect patient data: age, systolic BP, diabetes status, smoking status, HDL-C, total cholesterol, hs-CRP, parental history of MI before age 60, and BP treatment status
2. Compute natural logarithms of continuous variables (age, total cholesterol, HDL-C, systolic BP, hs-CRP)
3. Calculate the linear predictor using published coefficients
4. Convert linear predictor to 10-year risk using baseline survival function
5. Express result as a percentage

## Interpretation
- <5%: Low risk — lifestyle modifications recommended
- 5-10%: Intermediate risk — consider statin therapy; shared decision-making
- 10-20%: Moderate-high risk — statin therapy generally recommended
- >20%: High risk — aggressive risk factor modification and statin therapy strongly recommended

## Important Notes
- Originally developed and validated in women without diabetes; use with caution in diabetic women as diabetes-specific models (e.g., SCORE2-Diabetes) may be more appropriate
- Incorporating hs-CRP and family history can reclassify up to 40-50% of women into different risk categories
- Should be used in conjunction with clinical judgment

## References
- Ridker PM, Buring JE, Rifai N, Cook NR. Development and validation of improved algorithms for the assessment of global cardiovascular risk in women: the Reynolds Risk Score. JAMA. 2007;297(6):611-619.
- MDCalc: Reynolds Risk Score for Cardiovascular Risk in Women (https://www.mdcalc.com/calc/3932)

## How to Run
bash
python "Reynolds Risk Score for Cardiovascular Risk in Women/scripts/main.py" --patient_id <PATIENT_ID>
