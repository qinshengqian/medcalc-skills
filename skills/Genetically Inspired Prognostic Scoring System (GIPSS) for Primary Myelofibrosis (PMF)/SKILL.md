---
name: Genetically Inspired Prognostic Scoring System (GIPSS) for Primary Myelofibrosis (PMF)
description: Assesses the prognosis of primary myelofibrosis based solely on genomic markers including cytogenetic risk, driver mutations, and high molecular risk mutations.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: gipss_score
    type: integer
    description: Total GIPSS score (0-6)
  - name: risk_group
    type: string
    description: Risk category (Low, Low/Intermediate, Intermediate/High, High)
  - name: five_year_os
    type: string
    description: Estimated 5-year overall survival percentage
  - name: median_os
    type: string
    description: Estimated median overall survival
---

# Genetically Inspired Prognostic Scoring System (GIPSS) for Primary Myelofibrosis (PMF)

## Description
GIPSS is a purely genetic prognostic scoring system for primary myelofibrosis (PMF) that uses only genomic markers to assess prognosis. It was developed by Dr. Ayalew Tefferi and colleagues at Mayo Clinic to complement clinical scoring systems like DIPSS.

## Clinical Use Case
GIPSS is used for risk stratification of patients with primary myelofibrosis at any point in the disease course. It is particularly valuable when genetic data is available and can be combined with clinical prognostic tools (e.g., DIPSS Plus, MIPSS70) for more precise risk assessment.

## Calculation Steps
1. **Determine Karyotype Classification** (from cytogenetics report):
   - Favorable: 0 points
   - Unfavorable: +1 point
   - Very high risk (VHR): +2 points

2. **Assess Driver Mutations** (from molecular genetics report):
   - Type 1/like CALR mutation present: 0 points
   - Type 1/like CALR mutation absent: +1 point

3. **Assess High Molecular Risk (HMR) Mutations** (from molecular genetics report):
   - ASXL1 mutation present: +1 point
   - SRSF2 mutation present: +1 point
   - U2AF1Q157 mutation present: +1 point

4. **Sum all points** to get total GIPSS score (range 0-6)

5. **Determine Risk Group**:
   - 0 points: Low risk
   - 1 point: Low/Intermediate risk
   - 2 points: Intermediate/High risk
   - ≥3 points: High risk

## Interpretation

| Risk Group | Score | 5-Year OS | Median OS |
|---|---|---|---|
| Low | 0 | 94% | 26.4 years |
| Low/Intermediate | 1 | ~70-80% | ~7-10 years |
| Intermediate/High | 2 | ~40-50% | ~3-5 years |
| High | ≥3 | 17% | 1.3 years |

High-risk patients, especially young individuals with good functional status, may benefit from more aggressive treatments such as allogeneic stem cell transplantation. Low-risk patients may opt for conservative treatments without aggressive interventions.

## Data Extraction Logic
- **Cytogenetics**: Query examination_report table where exam_type = 'Cytogenetics' to find karyotype classification (favorable, unfavorable, or very high risk based on specific abnormalities like -7, i(17q), complex karyotype)
- **Molecular mutations**: Query examination_report table where exam_type = 'Molecular diagnostics' to find driver mutations (JAK2, CALR, MPL) and HMR mutations (ASXL1, SRSF2, U2AF1Q157)

## References
- Tefferi A, et al. GIPSS: genetically inspired prognostic scoring system for primary myelofibrosis. Leukemia. 2018;32(7):1631-1642.
- MDCalc: https://www.mdcalc.com/calc/10578/genetically-inspired-prognostic-scoring-system-gipss-primary-myelofibrosis-pmf

## How to Run
bash
python "Genetically Inspired Prognostic Scoring System (GIPSS) for Primary Myelofibrosis (PMF)/scripts/main.py" --patient_id <PATIENT_ID>
