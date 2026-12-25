---
name: Geneva Risk Score for Venous Thromboembolism (VTE) Prophylaxis
description: Assesses inpatients' risk of VTE to determine need for thromboprophylaxis
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: score
    type: integer
    description: Total Geneva Risk Score (0-21)
  - name: risk_category
    type: string
    description: Risk category - Low risk (<3) or High risk (≥3)
  - name: vte_risk_percent
    type: float
    description: Estimated VTE risk percentage based on score
---

# Geneva Risk Score for Venous Thromboembolism (VTE) Prophylaxis

## Description
The Geneva Risk Score for VTE Prophylaxis is a validated risk assessment model that predicts the need for venous thromboembolism (VTE) prophylaxis in hospitalized medical patients. It stratifies patients into low or high risk categories to guide thromboprophylaxis decisions.

**Important:** This score is distinct from the Geneva Score (Revised) for PE, which assesses the *diagnostic probability* of PE in patients presenting with relevant signs and symptoms.

## Clinical Use Case
Use this score for hospitalized adult medical patients to assess their baseline VTE risk and determine whether pharmacologic thromboprophylaxis is indicated. It complements clinical judgment when making therapeutic decisions.

## Calculation Steps
The score assigns points based on the following risk factors:

### 2-Point Risk Factors (Major):
- Cardiac failure: +2
- Respiratory failure: +2
- Recent stroke (<3 months ago): +2
- Recent myocardial infarction (<4 weeks ago): +2
- Acute infectious disease (including sepsis): +2
- Acute rheumatic disease: +2
- Active malignancy: +2
- Myeloproliferative syndrome: +2
- Nephrotic syndrome: +2
- Any prior VTE: +2
- Known hypercoagulable state: +2

### 1-Point Risk Factors (Minor):
- Immobilization for ≥3 days (<30 min of walking per day): +1
- Recent travel for >6 hours: +1
- Age >60 years: +1
- BMI >30 kg/m²: +1
- Chronic venous insufficiency: +1
- Pregnancy: +1
- Hormonal therapy (contraceptive or replacement therapy): +1
- Dehydration: +1

### Risk Stratification:
- **Low risk (score <3):** Routine pharmacologic thromboprophylaxis is generally not indicated. Prioritize early mobilization and reassess if status changes.
- **High risk (score ≥3):** Initiate pharmacologic prophylaxis per local protocol (e.g., LMWH/UFH) after bleeding-risk assessment. Emphasize early mobilization and use mechanical methods when pharmacologic agents are contraindicated or insufficient.

## Data Extraction Logic
The script extracts the following data from the EHR:
1. **Age** from `visit_inpatient.patient_age` or `examination_report.patient_age`
2. **Height and Weight** from `vital_signs` or `anethesia_record` to calculate BMI
3. **Diagnoses** from `diagnostic_record` to identify comorbidities (cardiac failure, respiratory failure, stroke, MI, malignancy, etc.)
4. **Medical history** from `admission_record` (past_medical_history, present_illness) for prior VTE, hypercoagulable states, hormonal therapy
5. **Immobilization** inferred from diagnosis (fracture, casting) and clinical context
6. **Gender** from `patient_information` to rule out pregnancy in males

## Interpretation
- Score 0-2: Low risk (~0.6-2% VTE risk) - pharmacologic prophylaxis NOT generally indicated
- Score ≥3: High risk (~3.5-7% VTE risk) - pharmacologic prophylaxis recommended after bleeding risk assessment

Always weigh bleeding risk before prescribing anticoagulant prophylaxis; consider a formal tool such as the IMPROVE Bleeding Risk Score.

## References
- Nendaz M, et al. Multicentre validation of the Geneva Risk Score for thromboembolic events in hospitalised medical patients. Thromb Haemost. 2014;112(4):693-699.
- Chopard P, et al. Risk assessment models for VTE in medical inpatients. JAMA Netw Open. 2024.
- MDCalc: Geneva Risk Score for VTE Prophylaxis. https://www.mdcalc.com/calc/10073/geneva-risk-score-venous-thromboembolism-vte-prophylaxis

## How to Run
bash
python "Geneva Risk Score for Venous Thromboembolism (VTE) Prophylaxis/scripts/main.py" --patient_id <PATIENT_ID>
