---
name: Khorana Risk Score for Venous Thromboembolism in Cancer Patients
description: Predicts risk of venous thromboembolism in cancer patients receiving chemotherapy
inputs:
  - name: cancer_type
    type: string
    description: Type of cancer diagnosis (e.g., pancreas, stomach, lung, lymphoma)
  - name: platelet_count
    type: float
    description: Pre-chemotherapy platelet count in x10^9/L
  - name: hemoglobin
    type: float
    description: Pre-chemotherapy hemoglobin in g/dL
  - name: wbc_count
    type: float
    description: Pre-chemotherapy white blood cell count in x10^9/L
  - name: bmi
    type: float
    description: Body mass index in kg/m²
outputs:
  - name: khorana_score
    type: integer
    description: Total Khorana risk score (0-6)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, High)
  - name: vte_rate
    type: string
    description: Estimated 2.5-month VTE rate
---

# Khorana Risk Score for Venous Thromboembolism in Cancer Patients

## Description
The Khorana Risk Score is a validated clinical prediction model that estimates the risk of symptomatic venous thromboembolism (VTE) in ambulatory cancer patients initiating chemotherapy. It was developed by Khorana et al. and validated in multiple prospective cohorts.

## Clinical Use Case
This score is used before initiating chemotherapy in cancer patients to assess their baseline VTE risk. It helps identify patients who may benefit from prophylactic anticoagulation. Patients at high risk (score ≥3) may be considered for primary thromboprophylaxis.

## Calculation Steps
1. **Cancer Type Score**:
   - Very high risk (stomach, pancreas): 2 points
   - High risk (lung, lymphoma, gynecologic, bladder, testicular): 1 point
   - Other cancer types: 0 points

2. **Pre-chemotherapy Platelet Count ≥ 350 × 10⁹/L**: 1 point

3. **Pre-chemotherapy Hemoglobin < 10 g/dL**: 1 point

4. **Pre-chemotherapy Leukocyte (WBC) Count > 11 × 10⁹/L**: 1 point

5. **BMI ≥ 35 kg/m²**: 1 point

Total score ranges from 0 to 6.

## Interpretation
| Score | Risk Category | 2.5-Month VTE Rate |
|-------|---------------|--------------------|
| 0     | Low           | 0.3–0.8%          |
| 1–2   | Intermediate  | 1.8–2.0%          |
| ≥3    | High          | 6.7–7.1%          |

Patients with a score ≥3 are considered high risk and may benefit from primary pharmacologic thromboprophylaxis (e.g., apixaban, rivaroxaban, or low-molecular-weight heparin) during chemotherapy.

## References
- Khorana AA, et al. Development and validation of a predictive model for chemotherapy-associated thrombosis. Blood. 2008;111(10):4902-4907.
- Ay C, et al. Prediction of venous thromboembolism in cancer patients with the Khorana score. J Thromb Haemost. 2012;10(12):2611-2618.

## How to Run
bash
python "Khorana Risk Score for Venous Thromboembolism in Cancer Patients/scripts/main.py" --patient_id <PATIENT_ID>
