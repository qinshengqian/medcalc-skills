---
name: ABIC Score for Alcoholic Hepatitis
description: Predicts survival and stratifies mortality risk at 90 days and 1 year in patients with alcoholic hepatitis using Age, Bilirubin, INR, and Creatinine.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: bilirubin
    type: float
    description: Serum total bilirubin in mg/dL
  - name: inr
    type: float
    description: International Normalized Ratio (INR)
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL
outputs:
  - name: abic_score
    type: float
    description: The calculated ABIC score
  - name: risk_category
    type: string
    description: Risk stratification category (Low, Intermediate, or High)
---

# ABIC Score for Alcoholic Hepatitis

## Description
The ABIC (Age, Bilirubin, INR, Creatinine) score is a validated prognostic tool that stratifies patients with alcoholic hepatitis into risk categories for 90-day and 1-year mortality. It was developed by Dominguez et al. (2008) as an alternative to the Maddrey Discriminant Function, providing a more granular risk stratification.

## Clinical Use Case
- Used in patients with a clinical diagnosis of alcoholic hepatitis
- Helps stratify short-term mortality risk to guide treatment intensity and monitoring
- Complements other prognostic scores (Maddrey DF, GAHS, MELD) in clinical decision-making
- Can inform discussions about transplant evaluation pathways

## Calculation Steps
The ABIC score is calculated using the formula:

**ABIC = (Age × 0.1) + (Bilirubin × 0.08) + (INR × 0.6) + (Creatinine × 1.4)**

Where:
- Age is in years
- Bilirubin is serum total bilirubin in mg/dL
- INR is the International Normalized Ratio
- Creatinine is serum creatinine in mg/dL

## Interpretation
| ABIC Score | Risk Category | 90-Day Mortality | Clinical Implication |
|------------|---------------|------------------|---------------------|
| < 6.71     | Low           | ~0%              | Consider outpatient management; steroids likely not indicated |
| 6.71–8.99  | Intermediate  | ~30%             | Consider inpatient management; steroids may be beneficial |
| ≥ 9.0      | High          | ~75%             | Aggressive inpatient management; steroids indicated; early transplant evaluation recommended |

## How to Run
bash
python "ABIC Score for Alcoholic Hepatitis/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Dominguez M, Rincón D, Abraldes JG, et al. A new scoring system for prognostic stratification of patients with alcoholic hepatitis. *Am J Gastroenterol*. 2008;103(11):2747-2756.
2. MDCalc ABIC Score: https://www.mdcalc.com/calc/10136/abic-score-alcoholic-hepatitis