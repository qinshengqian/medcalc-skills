---
name: Maddrey's Discriminant Function for Alcoholic Hepatitis
description: Calculates Maddrey's Discriminant Function (DF) to assess severity of alcoholic hepatitis and guide corticosteroid therapy decisions
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: df_score
    type: float
    description: Maddrey's Discriminant Function score
  - name: severity
    type: string
    description: Classification of severity (severe if DF >= 32, non-severe if DF < 32)
  - name: total_bilirubin
    type: float
    description: Total bilirubin in mg/dL
  - name: patient_pt
    type: float
    description: Patient prothrombin time in seconds
  - name: control_pt
    type: float
    description: Control prothrombin time in seconds (midpoint of lab reference range)
---

# Maddrey's Discriminant Function for Alcoholic Hepatitis

## Description
Maddrey's Discriminant Function (DF), also known as the Maddrey Score, is a prognostic scoring system used to assess the severity of alcoholic hepatitis. It helps identify patients who may benefit from corticosteroid therapy.

## Clinical Use Case
Used for patients with suspected or confirmed alcoholic hepatitis to:
- Determine disease severity
- Guide decision-making regarding corticosteroid therapy
- Establish baseline values for tracking treatment response
- Predict short-term mortality risk

## Calculation Steps
1. Retrieve the most recent Total Bilirubin (mg/dL) from laboratory results
2. Retrieve the most recent Prothrombin Time (PT) in seconds from laboratory results
3. Determine Control PT as the midpoint of the lab's normal reference range
4. Calculate DF = 4.6 × (Patient PT - Control PT) + Total Bilirubin

## Interpretation
- **DF < 32**: Non-severe alcoholic hepatitis; corticosteroids generally not indicated; supportive care
- **DF ≥ 32**: Severe alcoholic hepatitis; consider corticosteroid therapy (prednisolone 40 mg/day for 28 days or prednisone 40 mg/day); short-term mortality risk is significant (~30-35% at 28 days without treatment)
- **DF ≥ 32 with contraindications to steroids**: Consider pentoxifylline as alternative

## Important Notes
- The Lille Score should be calculated at day 7 of corticosteroid therapy to assess response
- If Lille Score > 0.45, corticosteroids should be discontinued due to non-response
- Control PT is typically the midpoint of the laboratory's normal reference range

## How to Run
bash
python "Maddrey's Discriminant Function for Alcoholic Hepatitis/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Maddrey WC, Boitnott JK, Bedine MS, Weber FL Jr, Mezey E, White RI Jr. Corticosteroid therapy of alcoholic hepatitis. Gastroenterology. 1978;75(2):193-199.
- Dunn W, Jamil LH, Brown LS, et al. MELD versus MELD-Na for predicting mortality in patients with alcoholic hepatitis. Hepatology. 2005;41(4):894-900.
- European Association for the Study of the Liver. EASL Clinical Practice Guidelines: Management of alcohol-related liver disease. J Hepatol. 2018;69(1):154-181.