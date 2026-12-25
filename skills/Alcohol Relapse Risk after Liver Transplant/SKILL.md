---
name: Alcohol Relapse Risk after Liver Transplant
description: Predicts the risk of alcohol relapse after liver transplantation based on the De Gottardi et al. (2007) scoring system, using duration of heavy drinking, daily drinks, prior inpatient treatment, psychiatric disorder, and abstinence duration.
inputs:
  - name: duration_heavy_drinking_years
    type: float
    description: Duration of heavy alcohol consumption in years (>5 years scores 2 points)
  - name: daily_drinks
    type: float
    description: Average number of alcoholic drinks per day (>5 drinks/day scores 2 points)
  - name: prior_inpatient_treatment
    type: boolean
    description: Whether the patient has had prior inpatient treatment for alcoholism (Yes = 1 point)
  - name: psychiatric_disorder
    type: boolean
    description: Whether the patient has a comorbid psychiatric disorder such as depression (Yes = 1 point)
  - name: abstinence_months
    type: float
    description: Duration of alcohol abstinence in months prior to transplant evaluation (contextual; <6 months = early remission)
outputs:
  - name: total_score
    type: integer
    description: Total Alcohol Relapse Risk Score (range 0-6)
  - name: risk_category
    type: string
    description: Risk classification - 'High' if score >= 3, 'Low' if score < 3
---

# Alcohol Relapse Risk after Liver Transplant

## Description
This calculator predicts the likelihood of alcohol relapse following liver transplantation using the validated De Gottardi et al. (2007) scoring system. It assigns points based on five clinical variables related to the severity and duration of alcohol use disorder, prior treatment history, psychiatric comorbidity, and abstinence duration.

## Clinical Use Case
Used during pre-transplant evaluation of patients with alcohol-related liver disease to assess the risk of post-transplant alcohol relapse. This informs decisions about transplant candidacy, the need for additional support structures and monitoring agreements, and whether the patient meets institutional sobriety requirements.

## Calculation Steps
1. **Duration of heavy drinking**: If >5 years, assign 2 points; otherwise 0 points.
2. **Number of daily drinks**: If >5 drinks/day, assign 2 points; otherwise 0 points.
3. **Prior alcoholism inpatient treatment**: If yes, assign 1 point; otherwise 0 points.
4. **Psychiatric disorder**: If present (e.g., depression, anxiety disorder), assign 1 point; otherwise 0 points.
5. **Abstinence duration**: Recorded for context; <6 months indicates early remission which may influence clinical decision-making beyond the numeric score.
6. **Total score**: Sum of points from steps 1-4 (range 0-6).
7. **Risk classification**: Score >= 3 = High risk; Score < 3 = Low risk.

## Interpretation
- **Low Risk (Score 0-2)**: Lower likelihood of post-transplant alcohol relapse. Standard pre-transplant monitoring and support may be sufficient.
- **High Risk (Score 3-6)**: Higher likelihood of post-transplant alcohol relapse. Enhanced support structures, mandatory addiction counseling, close monitoring agreements, and potentially longer sobriety requirements should be considered before proceeding with transplant listing.
- **Abstinence <6 months**: Early remission status; many transplant programs require >=6 months of sustained abstinence, though this is increasingly debated. Short abstinence duration is an additional concern irrespective of the numeric score.

## References
- De Gottardi A, Spahr L, Gelez P, et al. A simple score for predicting alcohol relapse after liver transplantation. Archives of Internal Medicine. 2007;167(11):1183-1188. doi:10.1001/archinte.167.11.1183
- QxMD Calculator: https://qxmd.com/calculate/calculator_194/alcohol-relapse-risk-after-liver-transplant

## How to Run

python Alcohol Relapse Risk after Liver Transplant/scripts/main.py --patient_id <PATIENT_ID>
