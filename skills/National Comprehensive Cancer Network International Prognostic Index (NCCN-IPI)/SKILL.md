---
name: National Comprehensive Cancer Network International Prognostic Index (NCCN-IPI)
description: Enhanced prognostic stratification for diffuse large B-cell lymphoma (DLBCL) in the rituximab era, predicting 5-year overall survival using refined age and LDH categories
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: ldh_value
    type: float
    description: Serum LDH value in U/L
  - name: ldh_uln
    type: float
    description: Upper limit of normal for LDH assay in U/L
  - name: ecog_ps
    type: integer
    description: ECOG performance status (0-4)
  - name: ann_arbor_stage
    type: string
    description: Ann Arbor stage (I, II, III, IV)
  - name: high_risk_extranodal_sites
    type: integer
    description: Number of high-risk extranodal sites involved (bone marrow, CNS, liver/GI tract, or lungs)
outputs:
  - name: nccn_ipi_score
    type: integer
    description: Total NCCN-IPI score (0-8)
  - name: risk_category
    type: string
    description: Risk category (Low, Low-Intermediate, High-Intermediate, High)
  - name: five_year_os
    type: string
    description: Expected 5-year overall survival percentage
---

# National Comprehensive Cancer Network International Prognostic Index (NCCN-IPI)

## Description
The NCCN-IPI is a refined version of the International Prognostic Index (IPI) specifically validated for DLBCL patients treated in the rituximab era. It provides more granular age stratification (using age as a continuous variable with more cutoffs) and LDH categorization (by multiples of ULN) than the original IPI, resulting in better discrimination of low- and high-risk patients.

## Clinical Use Case
Used at initial diagnosis of DLBCL to estimate prognosis and guide discussions about treatment goals and intensity. Particularly useful in elderly patients where the original IPI may underestimate risk due to its binary age cutoff at 60 years.

## Calculation Steps
### Scoring Components:

1. **Age** (0-3 points):
   - ≤40 years: 0 points
   - 41-60 years: 1 point
   - 61-75 years: 2 points
   - >75 years: 3 points

2. **LDH (normalized to ULN)** (0-2 points):
   - Normal (≤1× ULN): 0 points
   - Elevated >1-3× ULN: 1 point
   - Elevated >3× ULN: 2 points

3. **ECOG Performance Status** (0-1 point):
   - ECOG 0-1: 0 points
   - ECOG ≥2: 1 point

4. **Ann Arbor Stage** (0-1 point):
   - Stage I or II: 0 points
   - Stage III or IV: 1 point

5. **High-Risk Extranodal Involvement** (0-1 point):
   - ≤1 high-risk site (bone marrow, CNS, liver/GI tract, or lungs): 0 points
   - >1 high-risk site: 1 point

### Total Score Range: 0-8

## Interpretation

| Risk Category | Score | 5-Year OS |
|---|---|---|
| Low | 0-1 | 96% |
| Low-Intermediate | 2-3 | 85% |
| High-Intermediate | 4-5 | 69% |
| High | ≥6 | 49% |

## References
- Zhou Z, et al. Blood 2014;123(6):837-842. An enhanced International Prognostic Index (NCCN-IPI) for patients with DLBCL.
- International Non-Hodgkin's Lymphoma Prognostic Factors Project. NEJM 1993 (original IPI).

## How to Run
bash
python "National Comprehensive Cancer Network International Prognostic Index (NCCN-IPI)/scripts/main.py" --patient_id <PATIENT_ID>

