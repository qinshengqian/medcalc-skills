---
name: Systematic Coronary Risk Evaluation 2-Older Persons (SCORE2-OP)
description: Predicts 10-year CVD risk in older patients aged 70 years and older without established ASCVD, diabetes, CKD, or genetic/rare lipid or BP disorders.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: score2_op_risk_10yr
    type: float
    description: 10-year risk of fatal and nonfatal cardiovascular disease events (%)
  - name: risk_category
    type: string
    description: Risk stratification category (Low-moderate, High, or Very High)
  - name: applicable
    type: boolean
    description: Whether SCORE2-OP is applicable for the patient (requires age >= 70, no established ASCVD, no diabetes, no CKD)
---

# Systematic Coronary Risk Evaluation 2-Older Persons (SCORE2-OP)

## Description
SCORE2-OP predicts 10-year risk of fatal and nonfatal cardiovascular disease (CVD) events in older adults. It is specifically calibrated for patients aged 70 years and older, accounting for the distinct risk prediction challenges in this age group where age becomes a dominant factor in general risk models.

## Clinical Use Case
Use in apparently healthy people ≥70 years of age without established atherosclerotic cardiovascular disease (ASCVD), diabetes mellitus, chronic kidney disease (CKD), or genetic/rare lipid or blood pressure disorders for estimation of 10-year CVD risk.

For patients with type 2 diabetes, use SCORE2-Diabetes instead.
For patients <70 years without diabetes, use SCORE2.

## Calculation Steps
1. Retrieve patient demographics (sex, age) from patient_information table
2. Retrieve vital signs (systolic blood pressure) from vital_signs table
3. Retrieve lipid panel (total cholesterol, HDL cholesterol) from laboratory_result table
4. Retrieve smoking status and diabetes status from diagnostic_record table
5. Determine ESC risk region based on patient location/geography
6. Validate eligibility: age must be ≥70, no established ASCVD, no diabetes, no CKD
7. If eligible, compute the linear predictor using region-specific and sex-specific coefficients
8. Apply baseline survival function to obtain 10-year CVD risk
9. Classify into risk category per 2021 ESC Guidelines

## Interpretation
Risk Stratification for patients ≥70 years old:
- Low-moderate risk: <7.5%
- High risk: 7.5% to <15%
- Very High risk: ≥15%

Treatment Recommendations (2021 ESC Guidelines):
- Low to moderate risk: Risk factor treatment plan generally not recommended
- High risk: Risk factor treatment plan should be considered (i.e., blood pressure and LDL-C control)
- Very high risk: Risk factor treatment plan should be recommended (i.e., blood pressure as tolerated and LDL-C control)

## Important Notes
- SCORE2-OP is NOT applicable for patients <70 years of age
- SCORE2-OP is NOT applicable for patients with type 2 diabetes (use SCORE2-Diabetes)
- SCORE2-OP is NOT applicable for patients with established ASCVD, CKD, or genetic/rare lipid disorders
- If patient is ineligible for SCORE2-OP, the script will indicate inapplicability and suggest alternative calculators

## References
- SCORE2-OP risk prediction algorithms: estimating incident cardiovascular disease risk in older persons in Europe. Eur Heart J. 2021;42(25):2455-2466.
- 2021 ESC Guidelines on cardiovascular disease prevention in clinical practice. Eur Heart J. 2021;42(34):3227-3337.
- Visseren FLJ, Mach F, Smulders YM, et al. 2021 ESC Guidelines for the prevention of cardiovascular disease.

## How to Run
bash
python "Systematic Coronary Risk Evaluation 2-Older Persons (SCORE2-OP)/scripts/main.py" --patient_id <PATIENT_ID> --age <AGE>


Note: The `--age` argument is optional. It is needed only when the patient's `birth_date` is not available in the database. If provided, it overrides the age calculated from `birth_date`.