---
name: DIPSS/DIPSS Plus (Dynamic International Prognostic Scoring System) for Myelofibrosis
description: Risk stratification tool for myelofibrosis that predicts overall survival based on clinical and laboratory parameters. DIPSS is used at any time point during the disease course (dynamic), and DIPSS Plus adds cytogenetics, platelets, and transfusion status.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: dipss_score
    type: integer
    description: Total DIPSS score (0-6)
  - name: dipss_risk_category
    type: string
    description: DIPSS risk category (Low, Intermediate-1, Intermediate-2, High)
  - name: dipss_plus_score
    type: integer
    description: Total DIPSS Plus score (0-6)
  - name: dipss_plus_risk_category
    type: string
    description: DIPSS Plus risk category (Low, Intermediate-1, Intermediate-2, High)
  - name: median_survival_estimate
    type: string
    description: Estimated median survival based on DIPSS Plus risk category
---

# DIPSS/DIPSS Plus (Dynamic International Prognostic Scoring System) for Myelofibrosis

## Description
The DIPSS (Dynamic International Prognostic Scoring System) is a prognostic model for myelofibrosis that can be applied at any time during the disease course. It uses five clinical/laboratory variables to assign a risk score. DIPSS Plus extends this by incorporating three additional adverse prognostic factors: red cell transfusion requirement, thrombocytopenia, and unfavorable karyotype.

## Clinical Use Case
Used for risk stratification and prognostication in patients with primary myelofibrosis, post-PV myelofibrosis, or post-ET myelofibrosis. Helps guide decisions regarding allogeneic stem cell transplant eligibility and treatment intensity. High-risk patients should be evaluated for transplant, while lower-risk patients may be managed with JAK inhibitors or observation.

## Calculation Steps

### Step 1: DIPSS Scoring
Assign points for each of the 5 variables:

| Variable | Points |
|---|---|
| Age > 65 years | 1 |
| Hemoglobin < 10 g/dL | 2 |
| WBC > 25 × 10⁹/L | 1 |
| Peripheral blood blasts ≥ 1% | 1 |
| Constitutional symptoms (night sweats, unexplained weight loss >10%, or significant fatigue) | 1 |

### Step 2: DIPSS Risk Categories
- **Low risk**: 0 points
- **Intermediate-1**: 1 point
- **Intermediate-2**: 2 points
- **High risk**: ≥3 points

### Step 3: DIPSS Plus Scoring
Convert DIPSS risk category to a numeric value, then add 3 additional adverse factors:

| Factor | Points |
|---|---|
| DIPSS Low | 0 |
| DIPSS Intermediate-1 | 1 |
| DIPSS Intermediate-2 | 2 |
| DIPSS High | 3 |
| Red cell transfusion need | 1 |
| Platelet count < 100 × 10⁹/L | 1 |
| Unfavorable karyotype (complex karyotype ≥3 abnormalities, or sole/abnormalities of chromosome 5/7, i(17q), inv(3), -5/5q-, -7/7q-, trisomy 8, or translocation t(6/9)) | 1 |

### Step 4: DIPSS Plus Risk Categories
- **Low**: 0 points
- **Intermediate-1**: 1 point
- **Intermediate-2**: 2–3 points
- **High**: 4–6 points

## Interpretation

| DIPSS Plus Risk Category | Median Survival (years) |
|---|---|
| Low | ~15.4 |
| Intermediate-1 | ~6.5 |
| Intermediate-2 | ~2.9 |
| High | ~1.3 |

High-risk patients by DIPSS Plus should be considered for allogeneic stem cell transplantation. The presence of adverse mutations (ASXL1, SRSF2, EZH2) may further inform prognosis beyond DIPSS Plus.

## How to Run
bash
python "DIPSS-DIPSS Plus (Dynamic International Prognostic Scoring System) for Myelofibrosis/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Passamonti F, et al. A dynamic prognostic model to predict survival in primary myelofibrosis: a study by the IWG-MRT. Blood. 2010;115(9):1703-1708.
- Gangat N, et al. DIPSS Plus: a refined Dynamic International Prognostic Scoring System for primary myelofibrosis that incorporates prognostic information from karyotype, platelet count, and transfusion status. J Clin Oncol. 2011;29(4):392-397.