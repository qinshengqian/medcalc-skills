---
name: MELD Score (Original, Pre-2016, Model for End-Stage Liver Disease)
description: Quantifies end-stage liver disease severity for transplant planning and prognosis using bilirubin, INR, and creatinine.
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
    description: MELD score (rounded to nearest integer, range 6-40)
  - name: mortality_risk
    type: string
    description: 3-month mortality risk category
---

# MELD Score (Original, Pre-2016, Model for End-Stage Liver Disease)

## Description
The Model for End-Stage Liver Disease (MELD) score is a validated prognostic scoring system that quantifies the severity of chronic liver disease. The original (pre-2016) MELD score uses three objective laboratory values—bilirubin, INR, and creatinine—to predict short-term mortality in patients with end-stage liver disease. It is widely used for liver transplant allocation prioritization.

## Clinical Use Case
- Assessing severity and prognosis in patients with chronic liver disease or acute decompensation
- Prioritizing patients for liver transplantation
- Counseling patients and families about short-term prognosis
- Determining the need for expedited transplant referral

## Calculation Steps
1. Obtain the three required lab values:
   - Total serum bilirubin (mg/dL)
   - International Normalized Ratio (INR)
   - Serum creatinine (mg/dL)
2. Apply minimum value of 1 to each variable (to avoid ln(0))
3. Apply the formula:
   **MELD = 3.78 × ln(bilirubin) + 11.2 × ln(INR) + 9.57 × ln(creatinine) + 6.43**
4. Round the result to the nearest integer
5. Cap the score at a minimum of 6 and maximum of 40 for transplant allocation purposes

## Interpretation
| MELD Score | 3-Month Mortality | Category |
|------------|-------------------|----------|
| < 10       | ~1.9%            | Low risk |
| 10–19      | ~6.0%            | Moderate risk |
| 20–29      | ~19.6%           | High risk |
| 30–39      | ~52.6%           | Very high risk |
| ≥ 40       | ~71.3%           | Extremely high risk |

A MELD score ≥ 15 generally justifies transplant listing. Scores ≥ 30 warrant expedited transplant evaluation.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Kamath PS, et al. A model to predict survival in patients with end-stage liver disease. Hepatology. 2001;33(2):464-470.
- Wiesner R, et al. Model for end-stage liver disease (MELD) and allocation of donor livers. Gastroenterology. 2003;124(1):91-96.
- United Network for Organ Sharing (UNOS) MELD Calculator