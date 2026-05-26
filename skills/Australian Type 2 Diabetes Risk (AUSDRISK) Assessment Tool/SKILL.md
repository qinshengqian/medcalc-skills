---
name: Australian Type 2 Diabetes Risk (AUSDRISK) Assessment Tool
description: Estimates the 5-year risk of developing type 2 diabetes in adults aged 25+ without diagnosed diabetes, based on non-laboratory risk factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: ausdrisk_score
    type: integer
    description: Total AUSDRISK score (0-28 range)
  - name: risk_category
    type: string
    description: Risk classification (Low/Moderate/High)
---

# Australian Type 2 Diabetes Risk (AUSDRISK) Assessment Tool

## Description
The AUSDRISK tool estimates a person's risk of developing type 2 diabetes within the next 5 years. It was developed by the Baker IDI Heart and Diabetes Institute for the Australian population and is validated for adults aged 25 years and older who have not been diagnosed with diabetes.

## Clinical Use Case
Used in primary care and preventive health settings to identify individuals at high risk of developing type 2 diabetes so that early interventions (lifestyle modification, further diagnostic testing) can be implemented. In Australia, patients scoring ≥12 should be investigated for possible diabetes.

## Calculation Steps
The AUSDRISK score is the sum of points from the following risk factors:

1. **Age (years)**: <35=0, 35-44=2, 45-54=4, 55-64=6, ≥65=8
2. **Sex**: Female=0, Male=3
3. **Ethnicity/Country of Birth**: Not high-risk=0, Aboriginal/Torres Strait Islander, Pacific Islander, Southern Asian, or Middle Eastern=+1
4. **Parental history of diabetes**: No=0, Yes=3
5. **History of high blood glucose**: No=0, Yes=6
6. **Use of antihypertensive medications**: No=0, Yes=2
7. **Current smoker**: No=0, Yes=2
8. **Physical inactivity** (<150 min/week of moderate/vigorous activity): No=0, Yes=2
9. **Waist circumference** (recommended obesity parameter):
   - Males: <94 cm=0, 94-102 cm=4, >102 cm=7
   - Females: <80 cm=0, 80-88 cm=4, >88 cm=7

## Interpretation
- **Score 0-5**: Low risk (~1 in 100 will develop diabetes in 5 years)
- **Score 6-8**: Intermediate risk (~1 in 50 will develop diabetes in 5 years)
- **Score 9-11**: Intermediate risk (~1 in 30 will develop diabetes in 5 years)
- **Score 12-15**: High risk (~1 in 14 will develop diabetes in 5 years)
- **Score 16-19**: High risk (~1 in 7 will develop diabetes in 5 years)
- **Score 20-28**: Very high risk (~1 in 3 will develop diabetes in 5 years)

Patients scoring ≥12 should be investigated for possible diabetes and enrolled for lifestyle advice regarding diet, weight control, and exercise.

## How to Run
bash
python "Australian Type 2 Diabetes Risk (AUSDRISK) Assessment Tool/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Chen L, Magliano DJ, Balkau B, et al. AUSDRISK: an Australian Type 2 Diabetes Risk Assessment Tool based on demographic, lifestyle and simple anthropometric measures. Med J Aust. 2010;192(4):197-202.
- Australian Department of Health and Aged Care. The Australian Type 2 Diabetes Risk Assessment Tool (AUSDRISK).