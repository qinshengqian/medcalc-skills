---
name: Lille Model for Alcoholic Hepatitis
description: Predicts treatment response to corticosteroids in alcoholic hepatitis at day 7, determining whether to continue or stop therapy
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: lille_score
    type: float
    description: Lille score between 0 and 1 (≥0.45 indicates non-responder)
  - name: response_category
    type: string
    description: Treatment response category (Responder, Partial Responder, Non-Responder)
---

# Lille Model for Alcoholic Hepatitis

## Description
The Lille Model predicts treatment response to corticosteroids in patients with alcoholic hepatitis at day 7 of therapy. It integrates baseline parameters (age, albumin, creatinine, prothrombin time, bilirubin at day 0) with the change in bilirubin at day 7 to determine whether corticosteroid therapy should be continued or stopped.

## Clinical Use Case
Used at day 7 of corticosteroid therapy for alcoholic hepatitis to:
- Determine if the patient is responding to treatment
- Guide whether to continue the full steroid course or discontinue
- Inform prognosis and need for alternative strategies (e.g., early transplant evaluation)

## Calculation Steps
1. Retrieve baseline parameters at corticosteroid initiation: age (years), albumin (g/dL), creatinine (mg/dL), prothrombin time (PT, seconds), and total bilirubin (day 0, mg/dL)
2. Retrieve total bilirubin at day 7 of treatment (mg/dL)
3. Calculate the linear predictor using the original Louvet 2007 formula:
   LP = -3.801 + 0.039×age - 0.770×albumin(g/dL) + 0.104×bilirubin_D0(mg/dL) - 0.085×bilirubin_D7(mg/dL) + 0.847×creatinine(mg/dL) + 1.145×ln(PT seconds)
4. Calculate Lille Score = 1 / (1 + exp(-LP))
5. Classify response: <0.45 = Responder, 0.45-0.56 = Partial Responder, >0.56 = Non-Responder

## Interpretation
- **Score < 0.45 (Responder)**: Continue corticosteroids; favorable prognosis with ~85% 6-month survival
- **Score 0.45-0.56 (Partial Responder)**: Intermediate prognosis; clinical judgment required
- **Score > 0.56 (Non-Responder)**: Stop corticosteroids; poor prognosis with ~25% 6-month survival; consider early transplant evaluation or alternative therapies

## References
- Louvet A, et al. The Lille model: a new tool for therapeutic decision making in patients with severe alcoholic hepatitis treated with steroids. Hepatology. 2007;45(6):1348-1354.
- Mathurin P, et al. Corticosteroids improve short-term survival in patients with severe alcoholic hepatitis: meta-analysis of individual patient data. Gut. 2011;60(2):255-260.

## How to Run
bash
python "Lille Model for Alcoholic Hepatitis/scripts/main.py" --patient_id <PATIENT_ID>
