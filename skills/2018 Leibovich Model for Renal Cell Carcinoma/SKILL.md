---
name: 2018 Leibovich Model for Renal Cell Carcinoma
description: Predicts progression-free and cancer-specific survival in patients with non-metastatic clear cell renal cell carcinoma (ccRCC) after nephrectomy using pathologic T stage, tumor size, Fuhrman grade, tumor necrosis, and nodal status.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: total_score
    type: integer
    description: The Leibovich prognostic score (range 0-22)
  - name: risk_group
    type: string
    description: Risk category (Low, Intermediate, or High)
  - name: recurrence_risk_5yr
    type: string
    description: Estimated 5-year recurrence risk range
  - name: css_survival_5yr
    type: string
    description: Estimated 5-year cancer-specific survival range
---

# 2018 Leibovich Model for Renal Cell Carcinoma

## Description
The 2018 Leibovich Model is a validated prognostic scoring system for patients with non-metastatic clear cell renal cell carcinoma (ccRCC) who have undergone nephrectomy. It integrates clinical, surgical, and pathologic factors to predict progression-free survival and cancer-specific survival. The model was developed by Leibovich et al. at Mayo Clinic and represents an update to the original 2005 Leibovich score, with refined risk stratification.

## Clinical Use Case
This calculator is used after radical or partial nephrectomy for clear cell RCC to:
- Estimate the probability of disease recurrence
- Guide surveillance intensity decisions
- Inform discussions about adjuvant systemic therapy (e.g., pembrolizumab)
- Counsel patients regarding prognosis
- Identify candidates for clinical trials

## Calculation Steps

### Step 1: Extract Pathologic Data from EHR
Query the following patient data from the EHR database:
- Pathologic T stage (pT1, pT2, pT3a, pT3b, pT4)
- Tumor size in centimeters (greatest dimension)
- Fuhrman nuclear grade or WHO/ISUP grade (1, 2, 3, or 4) — WHO/ISUP grade is recognized as equivalent to Fuhrman grade for clear cell RCC
- Presence or absence of tumor necrosis
- Pathologic nodal status (N0 or N1)

### Step 2: Assign Points for Each Variable

| Variable | Value | Points |
|----------|-------|--------|
| **pT Stage** | T1 or T2 | 0 |
|  | T3a or T3b | 3 |
|  | T4 | 7 |
| **Tumor Size** | < 5 cm | 0 |
|  | 5–7 cm | 2 |
|  | > 7 cm | 4 |
| **Fuhrman Grade** | 1 or 2 | 0 |
|  | 3 | 3 |
|  | 4 | 5 |
| **Tumor Necrosis** | Absent | 0 |
|  | Present | 3 |
| **Nodal Status** | N0 | 0 |
|  | N1 | 5 |

### Step 3: Calculate Total Score
Sum the points from all five variables. Total score range: 0–22.

### Step 4: Assign Risk Group
- **Low Risk**: Score 0–5
- **Intermediate Risk**: Score 6–9
- **High Risk**: Score 10–22

### Step 5: Estimate Outcomes
Based on the risk group, estimate 5-year recurrence risk and cancer-specific survival:

| Risk Group | 5-Year Recurrence Risk | 5-Year Cancer-Specific Survival |
|------------|----------------------|-------------------------------|
| Low | 10–15% | 90–95% |
| Intermediate | 40–50% | 70–80% |
| High | 70–80% | 40–50% |

## Interpretation
- **Low Risk (0–5)**: Favorable prognosis; surveillance is typically recommended. Adjuvant therapy is generally not indicated.
- **Intermediate Risk (6–9)**: Moderate recurrence risk; surveillance versus adjuvant therapy may be discussed based on patient preferences and comorbidities.
- **High Risk (10–22)**: Substantial recurrence risk; adjuvant systemic therapy (e.g., pembrolizumab per KEYNOTE-564) should be strongly considered alongside close surveillance.

## References
1. Leibovich BC, Lohse CM, Cheville JC, et al. Predicting progression-free and cancer-specific survival after nephrectomy for non-metastatic clear cell renal cell carcinoma: a nomogram. J Urol. 2018.
2. Schmeusser BN, et al. 2018 Leibovich prognostic model for renal cell carcinoma: Performance in a large population. Cancer. 2024.
3. Choueiri TK, Tomczak P, Park SH, et al. Adjuvant Pembrolizumab in Renal-Cell Carcinoma (KEYNOTE-564). N Engl J Med. 2021.

## How to Run

To calculate the Leibovich score for a specific patient, execute the following command:

bash
python "2018 Leibovich Model for Renal Cell Carcinoma/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "2018 Leibovich Model for Renal Cell Carcinoma/scripts/main.py" --patient_id P000728_68f5cc2a


The script will:
1. Query the EHR database for the patient's diagnostic records and pathology data
2. Extract pT stage, tumor size, Fuhrman grade, necrosis status, and nodal status
3. Calculate the Leibovich score and assign a risk group
4. Output the score, risk group, and estimated 5-year outcomes