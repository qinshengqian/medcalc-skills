---
name: READMITS Score for Readmissions in Acute MI
description: Predicts 30-day readmission risk in patients admitted for acute myocardial infarction
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: readmits_score
    type: integer
    description: Total READMITS score (0-24)
  - name: risk_category
    type: string
    description: Qualitative readmission risk category (low, intermediate, or high)
---

# READMITS Score for Readmissions in Acute MI

## Description
The READMITS Score predicts 30-day readmission risk in patients admitted for myocardial infarction. The mnemonic stands for: **R**enal function, **E**levated BNP, **A**ge, **D**iabetes, **M**ale/Female, **I**ntervention (timely PCI), **T**ime-sensitive (sBP <100), **S**ex.

## Clinical Use Case
This score should be calculated on the first day of hospital admission for patients with acute MI. It helps identify patients at high risk for 30-day readmission who may benefit from targeted readmission reduction interventions (e.g., transition of care programs, scheduled outpatient follow-up prior to discharge, patient education).

## Calculation Steps
1. **Renal function**: Serum creatinine >2 mg/dL within first 24 hours → +6 points
2. **Elevated BNP or NT-proBNP**: BNP ≥50 pg/mL or NT-proBNP ≥125 pg/mL within first 24 hours → +8 points
3. **Diabetes mellitus history**: Yes → +4 points
4. **Sex**: Female → +2 points; Male → 0 points
5. **sBP <100 mmHg**: At any time within first 24 hours → +3 points
6. **Intervention with timely PCI**: No PCI within first 24 hours → +1 point; Yes → 0 points

Total score range: 0–24 points

## Interpretation
- **Low risk**: Score 0–5 → Low likelihood of 30-day readmission
- **Intermediate risk**: Score 6–11 → Moderate likelihood of 30-day readmission
- **High risk**: Score ≥12 → High likelihood of 30-day readmission; most likely to benefit from targeted readmission reduction interventions

## Important Notes
- This calculator is not externally validated and should be used with caution.
- Should be calculated on the first day of hospital admission.
- Readmission risk was strongly associated with clinical measures of severity; early implementation of guideline-recommended acute MI treatments likely plays an important role in preventing 30-day readmissions.

## References
- Nguyen OK, et al. Predicting 30-Day Hospital Readmissions in Acute Myocardial Infarction: The AMI READMITS Score. J Am Heart Assoc. 2018;7:e008892.
- MDCalc: https://www.mdcalc.com/calc/10148/readmits-score-readmissions-acute-mi

## How to Run
bash
python READMITS\ Score\ for\ Readmissions\ in\ Acute\ MI/scripts/main.py --patient_id <PATIENT_ID>
