---
name: Genetically Inspired Prognostic Scoring System (GIPSS) for Primary Myelofibrosis
description: Assesses the prognosis of primary myelofibrosis based solely on genomic markers (cytogenetics and mutation status).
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
    description: GIPSS risk category (Low, Low/Intermediate, Intermediate/High, High)
  - name: five_year_os
    type: string
    description: Estimated 5-year overall survival percentage
  - name: median_os
    type: string
    description: Estimated median overall survival
---

# Genetically Inspired Prognostic Scoring System (GIPSS) for Primary Myelofibrosis

## Description
GIPSS is a purely genomics-based prognostic scoring system for primary myelofibrosis (PMF) that uses cytogenetic classification and targeted mutation status to stratify patients into risk groups with distinct survival outcomes. It was developed by Tefferi et al. to complement clinical scoring systems like DIPSS/DIPSS-Plus.

## Clinical Use Case
GIPSS is used at diagnosis or during the disease course of PMF to refine prognostic estimates using genetic data alone. It is particularly valuable when genetic data reveals high-risk features that may not be fully captured by clinical scoring systems. Results should be combined with clinical prognostic tools for comprehensive risk assessment.

## Calculation Steps
1. **Karyotype Classification** (from cytogenetics report):
   - Favorable: 0 points
   - Unfavorable: +1 point
   - Very high risk (VHR): +2 points

2. **Driver Mutation**:
   - Type 1/like CALR mutation present: 0 points
   - Type 1/like CALR mutation absent: +1 point

3. **High Molecular Risk (HMR) Mutations** (each scored independently):
   - ASXL1 mutation present: +1 point
   - SRSF2 mutation present: +1 point
   - U2AF1Q157 mutation present: +1 point

4. **Total Score**: Sum all points (range 0-6)

5. **Risk Stratification**:
   - 0 points: Low risk (5-year OS ~94%, median OS ~26.4 years)
   - 1 point: Low/Intermediate risk
   - 2 points: Intermediate/High risk
   - ≥3 points: High risk (5-year OS ~17%, median OS ~1.3 years)

## Interpretation
- **Low risk (0 points)**: Excellent prognosis; conservative management appropriate
- **Low/Intermediate (1 point)**: Intermediate prognosis; consider combining with clinical scores
- **Intermediate/High (2 points)**: Concerning prognosis; aggressive monitoring warranted
- **High risk (≥3 points)**: Poor prognosis; young patients with good functional status should be considered for allogeneic stem cell transplantation

## How to Run
Execute the script with the patient_id argument:
bash
python Genetically Inspired Prognostic Scoring System (GIPSS) for Primary Myelofibrosis/scripts/main.py --patient_id <PATIENT_ID>


## References
- Tefferi A, et al. Genetically Inspired Prognostic Scoring System for Primary Myelofibrosis. Mayo Clinic.
- MDCalc: GIPSS for Primary Myelofibrosis (PMF)
- GIPSS incorporates cytogenetic risk and mutation data (ASXL1, SRSF2, U2AF1Q157, CALR) as published in Blood 2018.