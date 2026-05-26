---
name: HFA-ICOS Baseline Cardio-Oncology Risk Assessment for Anthracycline Chemotherapy
description: Stratifies cardiotoxicity risk in cancer patients scheduled to receive anthracycline-based chemotherapy using the HFA-ICOS risk assessment tool.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: score
    type: integer
    description: Total HFA-ICOS risk score (0-12)
  - name: risk_category
    type: string
    description: Risk category (Low, Medium, High, Very high)
---

# HFA-ICOS Baseline Cardio-Oncology Risk Assessment for Anthracycline Chemotherapy

## Description
The HFA-ICOS (Heart Failure Association - International Cardio-Oncology Society) Baseline Cardio-Oncology Risk Assessment for Anthracycline Chemotherapy is a validated clinical tool that stratifies cardiotoxicity risk in cancer patients before initiating anthracycline-based chemotherapy. It was developed by the Cardio-Oncology Study Group of the Heart Failure Association of the European Society of Cardiology.

## Clinical Use Case
This calculator should be used prior to initiating anthracycline-based chemotherapy (e.g., doxorubicin, epirubicin, daunorubicin) to assess a patient's baseline risk of developing cancer therapy-related cardiovascular toxicity (CTR-CVT). It helps guide decisions about cardiac monitoring frequency, cardio-protective strategies, and the need for cardio-oncology referral.

## Calculation Steps

### Step 1: Assess Previous Cardiovascular Disease
Each of the following contributes 1 point if present:
- Heart failure or cardiomyopathy
- Severe valvular heart disease
- Myocardial infarction or previous coronary revascularization (PCI or CABG)
- Stable angina

### Step 2: Assess Baseline LVEF
- LVEF >54%: 0 points
- LVEF 50-54%: 1 point
- LVEF <50%: 2 points

### Step 3: Assess Cardiac Biomarkers
Each of the following contributes 1 point if elevated:
- Elevated baseline troponin
- Elevated baseline BNP or NT-proBNP

### Step 4: Assess Demographic and Cardiovascular Risk Factors
- Age <65: 0 points; Age 65-79: 1 point; Age ≥80: 2 points
- Hypertension: 1 point
- Diabetes mellitus: 1 point
- Chronic kidney disease: 1 point

### Step 5: Assess Previous Cardiotoxic Cancer Treatment
Each of the following contributes 1 point if present:
- Previous anthracycline exposure
- Prior radiotherapy to left chest or mediastinum
- Previous non-anthracycline-based chemotherapy

### Step 6: Assess Lifestyle Risk Factors
Each of the following contributes 1 point if present:
- Current smoker or significant smoking history
- Obesity (BMI >30 kg/m²)

### Step 7: Calculate Total Score and Determine Risk Category
- Score 0: Low risk
- Score 1-2: Medium risk
- Score 3-4: High risk
- Score ≥5: Very high risk

### Additional Consideration
- Total planned cumulative dose of anthracycline ≥250 mg/m² (e.g., doxorubicin) is independently considered higher risk

## Interpretation

| Risk Category | Score | Management |
|---|---|---|
| Low | 0 | Continue treatment with appropriate cardiovascular surveillance |
| Medium | 1-2 | Closer CV monitoring; manage CV risk factors; consider cardio-oncology/cardiology referral |
| High | 3-4 | Discuss risks/benefits of chemotherapy; initiate closer cardiac monitoring; refer for cardio-oncology/cardiology assessment |
| Very High | ≥5 | Discuss risks/benefits of chemotherapy; initiate close cardiac monitoring; refer for cardio-oncology/cardiology assessment to optimise risk factors and provide personalised management plan |

## How to Run
bash
python "HFA-ICOS Baseline Cardio-Oncology Risk Assessment for Anthracycline Chemotherapy/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Lyon AR, López-Fernández T, Couch LS, et al. 2022 ESC Guidelines on cardio-oncology. Eur Heart J. 2022;43(41):4229-4361.
2. López-Fernández T, Ávila MS, Oliva-Sandoval MJ, et al. Baseline cardiovascular risk assessment in cancer patients scheduled to receive cardiotoxic cancer therapies. Eur Heart J. 2021;42(12):1168-1179.
3. Rivero-Santana B, et al. Anthracycline-induced cardiovascular toxicity: validation of the HFA-ICOS risk score. Eur Heart J. 2024.