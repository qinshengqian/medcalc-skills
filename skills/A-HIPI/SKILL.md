---
name: A-HIPI
description: Advanced-Stage Hodgkin Lymphoma International Prognostic Index - predicts probability of progression or death within 5 years for patients with advanced-stage classic Hodgkin lymphoma
inputs:
  - name: age
    type: integer
    description: Patient age in years (range 18-65)
  - name: gender
    type: string
    description: Patient gender (Male/Female)
  - name: albumin
    type: float
    description: Serum albumin level in g/dL
  - name: hemoglobin
    type: float
    description: Hemoglobin level in g/dL
  - name: lymphocyte_count
    type: float
    description: Absolute lymphocyte count in x10^9/L (threshold < 0.75 scores 1 point)
  - name: stage
    type: string
    description: Ann Arbor clinical stage (e.g., II, III, IV) - oncology specific
  - name: bulk
    type: string
    description: Bulky disease status (Yes/No) - defined as mediastinal mass ratio >=1/3 or any node >=10cm
outputs:
  - name: a_hipi_score
    type: integer
    description: Total A-HIPI points (0-7), higher score indicates worse prognosis
  - name: risk_group
    type: string
    description: Risk stratification category (Low 0-2, Intermediate 3-4, High 5-7)
---

# A-HIPI

## Description
The Advanced-Stage Hodgkin Lymphoma International Prognostic Index (A-HIPI) is a clinical prediction model developed from individual patient data of 4,027 patients treated in eight international advanced-stage classic Hodgkin lymphoma clinical trials (1996-2019). It was validated in a cohort of 1,431 patients from four large prospective cHL cohorts and registries. The model predicts the probability of progression or death within the first five years after starting front-line therapy.

## Clinical Use Case
A-HIPI is used for prognostic assessment in patients diagnosed with advanced-stage classic Hodgkin lymphoma. It is NOT a general risk assessment tool for other conditions such as pressure injury risk. Clinicians should use this tool only when evaluating patients with confirmed advanced-stage Hodgkin lymphoma to estimate individualized risk and guide treatment decisions.

## Calculation Steps
1. Retrieve patient demographics (age from birth_date, gender) from patient_information table
2. Retrieve laboratory values (albumin, hemoglobin, absolute lymphocyte count) from laboratory_result table
3. Retrieve oncology-specific data (stage from diagnostic_record, bulk from examination_report) from clinical documentation
4. Validate all core inputs are available (age, albumin, hemoglobin, lymphocyte count)
5. Apply the A-HIPI points-based scoring system (1 point each for 7 criteria):
   - Age > 45 years
   - Albumin < 4.0 g/dL
   - Hemoglobin < 12.0 g/dL
   - Lymphocyte count < 0.75 x10^9/L
   - Male gender
   - Bulk disease (mediastinal bulk >1/3 thoracic diameter or any node >=10 cm)
   - Advanced stage (III or IV)
6. Classify into risk group based on total points

### Input Requirements
- **Age**: Patient age at diagnosis (18-65 years)
- **Gender**: Male or Female
- **Albumin**: Serum albumin in g/dL (continuous variable)
- **Hemoglobin**: Hemoglobin in g/dL (continuous variable)
- **Lymphocyte count**: Absolute lymphocyte count in x10^9/L (continuous variable)
- **Stage**: Ann Arbor clinical stage (oncology-specific; must be documented in oncology records)
- **Bulk**: Bulky disease status (oncology-specific; must be documented in oncology records)

### Missing Data Handling
If oncology-specific inputs (stage, bulk) are not documented in the EHR, the A-HIPI cannot be calculated. This commonly occurs when:
- The patient does not have Hodgkin lymphoma
- The patient has early-stage disease (use E-HIPI instead)
- Oncology staging has not yet been completed

## Interpretation
- Score 0–2: Low risk
- Score 3–4: Intermediate risk
- Score 5–7: High risk
- Higher scores indicate worse prognosis
- Risk groups inform treatment intensity and clinical trial eligibility
- The model is specifically validated for advanced-stage classic Hodgkin lymphoma only

## Important Notes
- A-HIPI is an oncology prognostic tool, NOT a pressure injury or general risk assessment
- If the clinical context is pressure injury risk, use the Braden Scale or similar tools instead
- If the patient has early-stage cHL, the E-HIPI model should be used

## References
- Rodday AM, Parsons SK, Upshaw JN, et al. The Advanced-Stage Hodgkin Lymphoma International Prognostic Index: Development and Validation of a Clinical Prediction Model From the HoLISTIC Consortium. Journal of Clinical Oncology. 2022 Dec 10. doi: 10.1200/JCO.22.02473. PMID: 36495588.
- Maurer MJ, et al. The A-HIPI prediction model in advanced-stage Hodgkin lymphoma: identification of risk groups and creation of an online tool. Blood Advances. 2025;9(6):1366.

## How to Run
bash
python A-HIPI/scripts/main.py --patient_id <PATIENT_ID>
