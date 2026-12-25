---
name: VACS Index (Veterans Aging Cohort Study)
description: Calculates the VACS Index score to predict all-cause mortality risk in HIV-infected individuals based on age, CD4 count, HIV-1 RNA, hemoglobin, FIB-4, eGFR, and HCV co-infection status.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: gender
    type: string
    description: Patient gender (Male/Female)
  - name: cd4_count
    type: integer
    description: CD4 T-cell count in cells/uL
  - name: hiv_rna
    type: integer
    description: HIV-1 RNA viral load in copies/mL
  - name: hemoglobin
    type: float
    description: Hemoglobin in g/dL
  - name: platelets
    type: integer
    description: Platelet count in 10^9/L
  - name: ast
    type: float
    description: Aspartate aminotransferase in U/L
  - name: alt
    type: float
    description: Alanine aminotransferase in U/L
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL
  - name: hcv_status
    type: string
    description: Hepatitis C co-infection status (Positive/Negative)
outputs:
  - name: vacs_score
    type: integer
    description: Total VACS Index score
  - name: fib4
    type: float
    description: Calculated FIB-4 value
  - name: egfr
    type: float
    description: Calculated eGFR using MDRD formula
  - name: five_year_mortality_estimate
    type: string
    description: Estimated 5-year all-cause mortality risk category
---

# VACS Index (Veterans Aging Cohort Study)

## Description
The VACS Index is a prognostic scoring system for HIV-infected individuals that integrates age, HIV biomarkers (CD4 count, HIV-1 RNA), and indicators of organ system injury (hemoglobin, FIB-4, eGFR, HCV co-infection) to predict all-cause mortality risk.

## Clinical Use Case
Used to assess mortality risk in HIV-infected patients, particularly those on antiretroviral therapy. Helps guide decisions about aggressiveness of diagnostic workup, prophylaxis, and clinical monitoring intensity.

## Calculation Steps

### Step 1: Calculate Intermediate Values
- **FIB-4** = (Age × AST) / (Platelets in 10^9/L × √ALT)
- **eGFR** (MDRD) = 186.3 × (Creatinine)^-1.154 × (Age)^-0.203 × (0.742 if female) × (1.21 if Black)

### Step 2: Assign Points for Each Component

| Component | Level | Points |
|-----------|-------|--------|
| **Age** | <50 | 0 |
| | 50-64 | 12 |
| | ≥65 | 27 |
| **CD4 (cells/mm³)** | ≥500 | 0 |
| | 350-499 | 6 |
| | 200-349 | 6 |
| | 100-199 | 10 |
| | 50-99 | 28 |
| | <50 | 29 |
| **HIV-1 RNA (copies/mL)** | <500 | 0 |
| | 500-100,000 | 7 |
| | ≥100,000 | 14 |
| **Hemoglobin (g/dL)** | ≥14 | 0 |
| | 12-13.9 | 10 |
| | 10-11.9 | 22 |
| | <10 | 38 |
| **FIB-4** | <1.45 | 0 |
| | 1.45-3.25 | 6 |
| | >3.25 | 25 |
| **eGFR (mL/min)** | ≥60 | 0 |
| | 45-59.9 | 6 |
| | 30-44.9 | 8 |
| | <30 | 26 |
| **HCV Co-Infection** | Positive | 5 |
| | Negative | 0 |

### Step 3: Sum Points
Total VACS Index Score = sum of all component points.

### Step 4: Interpret Score
- Score 0-15: Low risk (~2-5% 5-year mortality)
- Score 16-30: Low-moderate risk (~5-10% 5-year mortality)
- Score 31-45: Moderate risk (~10-20% 5-year mortality)
- Score 46-60: High-moderate risk (~20-40% 5-year mortality)
- Score >60: High risk (>40% 5-year mortality)
- Each 5-point increment approximately doubles mortality hazard
- A score of ~38 corresponds to approximately 1% baseline 5-year mortality; each 10-unit increase approximately doubles risk

## Interpretation
Higher scores indicate greater mortality risk. The VACS Index has demonstrated C-statistics of 0.77-0.81 for predicting 5-year all-cause mortality, which is considered good to very good discrimination. It outperforms indices restricted to CD4, HIV RNA, and age alone.

## References
- Justice AC et al. Predictive Accuracy of the VACS Index for Mortality with HIV Infection: A North American Cross Cohort Analysis. J Acquir Immune Defic Syndr. 2013;62(2):149-163.
- Tate JP et al. The VACS Index: An internationally generalizable risk index for mortality after one year of antiretroviral therapy. AIDS. 2012.

## How to Run
bash
python "VACS Index/scripts/main.py" --patient_id <PATIENT_ID>
