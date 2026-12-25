---
name: United Kingdom Model for End-Stage Liver Disease (UKELD)
description: Predicts mortality in end-stage liver disease patients for transplant planning (UK-specific). Uses bilirubin, INR, creatinine, and sodium with a logarithmic formula.
inputs:
  - name: bilirubin
    type: float
    description: Total serum bilirubin in mg/dL (converted to µmol/L internally: 1 mg/dL = 17.1 µmol/L)
  - name: inr
    type: float
    description: International Normalized Ratio (INR)
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL (converted to µmol/L internally: 1 mg/dL = 88.4 µmol/L)
  - name: sodium
    type: float
    description: Serum sodium in mEq/L (mmol/L)
outputs:
  - name: ukeld_score
    type: float
    description: UKELD score; score >= 49 indicates eligibility for UK liver transplant waiting list (>9% 1-year mortality)
---

# United Kingdom Model for End-Stage Liver Disease (UKELD)

## Description
The UKELD score is a UK-specific prognostic model for patients with end-stage liver disease. It predicts mortality risk and is used to determine eligibility for the UK liver transplant waiting list. A score of 49 or above indicates that the patient has a greater than 9% 1-year mortality risk and meets the threshold for active transplant listing.

## Clinical Use Case
- Used in the evaluation of patients with chronic liver disease being considered for liver transplantation in the United Kingdom
- Complements MELD/MELD-Na scoring used in the US/UNOS system
- Helps determine whether a patient meets the minimum mortality threshold for transplant listing under NHS Blood and Transplant policy

## Calculation Steps
1. Convert bilirubin from mg/dL to µmol/L: multiply by 17.1
2. Convert creatinine from mg/dL to µmol/L: multiply by 88.4
3. Apply the UKELD formula:
   UKELD = (5.11 × ln(bilirubin_µmol/L)) + (9.76 × ln(INR)) + (3.78 × ln(creatinine_µmol/L)) - (11.7 × ln(sodium_mmol/L)) + 67.3
4. Interpret the score:
   - Score ≥ 49: Meets threshold for UK liver transplant waiting list (indicates >9% 1-year mortality)
   - Score < 49: Does not meet listing threshold

## Interpretation
| UKELD Score | 1-Year Mortality | Transplant Listing |
|-------------|-------------------|-------------------|
| < 49        | < 9%              | Not eligible      |
| ≥ 49        | ≥ 9%              | Eligible for listing |

Higher scores indicate progressively greater mortality risk and greater transplant urgency.

## How to Run
bash
python "United Kingdom Model for End-Stage Liver Disease (UKELD)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Neuberger J, Gimson A, Davies M, et al. Selection of patients for liver transplantation and allocation of donated livers in the UK. Gut. 2008;57(2):252-257.
- MELD-UKELD comparison: https://www.mdcalc.com/calc/10147/united-kingdom-model-end-stage-liver-disease-ukeld
- NHS Blood and Transplant liver transplantation policies: https://www.odt.nhs.uk/transplantation/tools-policies-and-guidance/policies-and-guidance/