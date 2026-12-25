---
name: Warfarin Bleeding Risk - Elderly
description: Estimate 90-day risk of major bleeding in patients on warfarin who are >65 years old
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: gender
    type: string
    description: Patient gender (Male/Female)
  - name: remote_bleeding_event
    type: boolean
    description: History of remote bleeding event (>90 days prior)
  - name: recent_bleeding_event
    type: boolean
    description: History of recent bleeding event (within 90 days)
  - name: alcohol_drug_abuse
    type: boolean
    description: History of alcohol or drug abuse
  - name: diabetes
    type: boolean
    description: Diagnosis of diabetes mellitus
  - name: anemia_hct_under_30
    type: boolean
    description: Anemia defined as hematocrit <30%
  - name: concurrent_antiplatelet_use
    type: boolean
    description: Concurrent use of antiplatelet drugs (e.g., aspirin, clopidogrel)
outputs:
  - name: score
    type: integer
    description: Total Warfarin Bleeding Risk score (0-8)
  - name: risk_category
    type: string
    description: 90-day bleeding risk category (Low/Moderate/High)
---

# Warfarin Bleeding Risk - Elderly

## Description
This bleeding risk score was developed to guide the clinical use of warfarin in the elderly atrial fibrillation (AF) population. It uses clinical variables to predict the 90-day risk of acute bleeding event from the index AF hospitalization. Major bleeding was defined as hospital admission for either a GI hemorrhage or intracranial hemorrhage.

## Clinical Use Case
Used in elderly patients (>65 years) with atrial fibrillation who are being considered for warfarin anticoagulation therapy. Helps quantify bleeding risk to inform shared decision-making about anticoagulant choice, particularly when comparing warfarin against DOACs.

## Calculation Steps
1. Age >75 years: +1 point
2. Female gender: +1 point
3. Remote bleeding event: +1 point
4. Recent bleeding event: +2 points
5. Alcohol or drug abuse: +1 point
6. Diabetes: +1 point
7. Anemia (Hematocrit <30%): +1 point
8. Concurrent antiplatelet drug use: +1 point

Total score ranges from 0 to 8.

## Interpretation
- Score 0-1: Low 90-day bleeding risk
- Score 2: Moderate 90-day bleeding risk
- Score ≥3: High 90-day bleeding risk

Higher scores indicate greater risk of major bleeding (GI hemorrhage or intracranial hemorrhage) within 90 days of starting warfarin.

## How to Run
bash
python "Warfarin Bleeding Risk - Elderly/scripts/main.py" --patient_id <PATIENT_ID>



## References
Shireman TI, Mahnken JD, Howard PA, Kresowik TF, Hou Q, Ellerbeck EF. Development of a contemporary bleeding risk model for elderly warfarin recipients. Chest 2006; 130(5):1390-1396.