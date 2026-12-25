---
name: MELD Score (Original, Pre-2016, Model for End-Stage Liver Disease)
description: Quantifies severity of end-stage liver disease for transplant planning and prognosis using bilirubin, INR, and creatinine.
inputs:
  - name: bilirubin
    type: float
    description: Total serum bilirubin in mg/dL
  - name: inr
    type: float
    description: International Normalized Ratio (INR)
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL
outputs:
  - name: meld_score
    type: integer
    description: MELD score (range 6-40), higher indicates more severe disease
---

# MELD Score (Original, Pre-2016, Model for End-Stage Liver Disease)

## Description
The original Model for End-Stage Liver Disease (MELD) score is a validated prognostic tool that quantifies the severity of chronic liver disease. It was developed to predict short-term mortality in patients with end-stage liver disease and is used primarily for liver transplant allocation prioritization.

## Clinical Use Case
- Prioritize patients on the liver transplant waiting list
- Assess short-term prognosis in chronic liver disease
- Guide transplant referral decisions
- Evaluate hepatic dysfunction severity in acute-on-chronic liver failure

Note: This is the **original (pre-2016)** MELD score. In January 2016, UNOS/OPTN adopted MELD 3.0 which incorporates albumin and sex. The original MELD remains widely referenced in clinical literature.

## Calculation Steps
1. Obtain the three laboratory values:
   - Total serum bilirubin (mg/dL)
   - International Normalized Ratio (INR)
   - Serum creatinine (mg/dL)

2. Apply bounds:
   - All values < 1.0 are set to 1.0 (to avoid negative logarithms)
   - Creatinine is capped at 4.0 mg/dL (reflects dialysis-equivalent renal failure)
   - Bilirubin is capped at 40.0 mg/dL

3. Calculate the MELD score:
   MELD = 3.78 × ln(bilirubin) + 11.2 × ln(INR) + 9.57 × ln(creatinine) + 6.43

4. Round the result to the nearest integer.

5. The score ranges from 6 to 40.

## Interpretation
| MELD Score | 3-Month Mortality | Interpretation |
|------------|-------------------|----------------|
| < 9        | ~1.9%             | Low severity |
| 10–19      | ~6.0%             | Moderate severity |
| 20–29      | ~19.6%            | High severity |
| 30–39      | ~52.6%            | Very high severity |
| ≥ 40       | ~71.3%            | Extremely high severity |

- **MELD ≥ 15**: Generally considered the threshold where liver transplant benefit outweighs risk
- **MELD ≥ 30**: Very high short-term mortality; expedited transplant evaluation warranted
- **MELD ≥ 40**: Maximum score; extremely high mortality without transplant

## References
- Kamath PS, et al. A model to predict survival in patients with end-stage liver disease. Hepatology. 2001;33(2):464-470.
- Wiesner R, et al. MELD and PELD: Application of Survival Models to Liver Allocation. Liver Transplantation. 2001;7(7):567-580.
- UNOS/OPTN Policy Notice (2016) for MELD-Na and MELD 3.0 updates.

## How to Run
bash
python "MELD Score (Original, Pre-2016, Model for End-Stage Liver Disease)/scripts/main.py" --patient_id <PATIENT_ID>
