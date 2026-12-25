---
name: Glasgow Alcoholic Hepatitis Score
description: Predicts mortality in patients with alcoholic hepatitis using age and key lab results.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: wbc
    type: float
    description: White blood cell count in ×10³/µL
  - name: bun
    type: float
    description: Blood urea nitrogen in mg/dL
  - name: bilirubin
    type: float
    description: Total bilirubin in mg/dL
  - name: pt
    type: float
    description: Prothrombin time in seconds
  - name: pt_normal
    type: float
    description: Lab normal/control PT value in seconds (upper limit of reference range)
outputs:
  - name: gahs_score
    type: integer
    description: Glasgow Alcoholic Hepatitis Score (range 0-6)
  - name: severity
    type: string
    description: Risk category based on score (Severe if ≥4, Non-severe if <4)
---

# Glasgow Alcoholic Hepatitis Score

## Description
The Glasgow Alcoholic Hepatitis Score (GAHS) predicts mortality in patients with alcoholic hepatitis using age and key laboratory results. It provides an independent early mortality assessment that complements other prognostic tools like Maddrey's DF and MELD.

## Clinical Use Case
Used in patients with alcoholic hepatitis to:
- Assess early mortality risk
- Identify patients who may benefit from corticosteroid therapy
- Corroborate severity assessments from other scoring systems
- Guide decisions about monitoring intensity and care setting

## Calculation Steps
Score is calculated using **binary threshold scoring** (range 0–6):

| Variable | Threshold | Points |
|----------|-----------|--------|
| Age | >50 years | +1 |
| Bilirubin | >10 mg/dL | +1 |
| WBC | >13 ×10³/µL | +1 |
| PT prolongation | >4 sec above lab normal | +1 |
| BUN | >25 mg/dL | +2 |

**Total Score** = Sum of all applicable points (range 0–6)

## Interpretation
- **Score ≥4**: Indicates severe alcoholic hepatitis with significantly increased mortality risk; supports initiation of corticosteroid therapy if no contraindications
  - 28-day mortality: ~42-52% without treatment
  - 84-day mortality: ~56-64% without treatment
- **Score <4**: Lower mortality risk; corticosteroid benefit less certain
  - 28-day mortality: ~5-9%
  - 84-day mortality: ~11-17%

A high GAHS corroborates findings from Maddrey's DF and MELD, and should prompt:
- Consideration of intensive monitoring
- Evaluation for higher-acuity care setting
- Early involvement of hepatology and transplant teams
- Advance care planning discussions with patient and family

## How to Run
bash
python "Glasgow Alcoholic Hepatitis Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Forrest EH, et al. The Glasgow Alcoholic Hepatitis Score identifies patients who may benefit from corticosteroids. Gut. 2007;56(12):1743-1746.
- Forrest EH, et al. Analysis of factors predictive of mortality in alcoholic hepatitis and derivation and validation of the Glasgow alcoholic hepatitis score. Gut. 2005;54(8):1174-1179.