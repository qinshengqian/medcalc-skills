---
name: DIPSS/DIPSS Plus (Dynamic International Prognostic Scoring System) for Myelofibrosis
description: Estimates survival in patients with primary myelofibrosis using DIPSS and DIPSS Plus scoring systems. DIPSS Plus incorporates karyotype, platelet count, and transfusion dependency in addition to the five DIPSS variables.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: dipss_score
    type: integer
    description: The DIPSS score (sum of points from 5 variables)
  - name: dipss_plus_score
    type: integer
    description: The DIPSS Plus score (DIPSS score plus additional points for karyotype, platelets, transfusion dependency)
  - name: risk_category
    type: string
    description: Risk category based on DIPSS Plus score (Low, Intermediate-1, Intermediate-2, High)
  - name: median_survival
    type: string
    description: Estimated median overall survival based on risk category
---

# DIPSS/DIPSS Plus (Dynamic International Prognostic Scoring System) for Myelofibrosis

## Description
The DIPSS (Dynamic International Prognostic Scoring System) was developed by the International Working Group for Myeloproliferative Neoplasms Research and Treatment (IWG-MRT) to estimate survival in patients with primary myelofibrosis. It uses five clinical variables that can be assessed at any time during the disease course:

1. Age >65 years
2. Hemoglobin <10 g/dL
3. White blood cell count >25,000/μL
4. Peripheral blood blasts ≥1%
5. Constitutional symptoms (fever, night sweats, weight loss >10% over 6 months)

The DIPSS Plus refines the DIPSS by adding three additional prognostic variables:
1. Platelet count <100 × 10⁹/L
2. Red cell transfusion dependency
3. Unfavorable karyotype (complex karyotype or sole/major abnormalities of -7/7q-, i(17q), inv(3)/3q21, 12p-, 11q23)

## Clinical Use Case
Used for risk stratification and prognostication in patients with primary myelofibrosis to guide management decisions, including timing of allogeneic stem cell transplantation evaluation versus medical management with JAK inhibitors.

## Calculation Steps

### DIPSS Scoring (each variable = 1 point if present):
- Age >65 years: 1 point
- Hemoglobin <10 g/dL: 1 point
- WBC >25,000/μL: 1 point
- Peripheral blood blasts ≥1%: 1 point
- Constitutional symptoms: 1 point

### DIPSS Plus Additional Points:
- Platelet count <100 × 10⁹/L: 1 point
- Red cell transfusion dependency: 1 point
- Unfavorable karyotype: 1 point

### Risk Stratification (based on total DIPSS Plus score):
| Score | Risk Category | Median Overall Survival |
|-------|---------------|----------------------|
| 0-1 | Low | Not reached (>11 years) |
| 2-3 | Intermediate-1 | ~6.5 years |
| 4-5 | Intermediate-2 | ~2.9 years |
| ≥6 | High | ~1.3 years |

## Interpretation
- **High and Intermediate-2 risk:** Consider more aggressive treatments, including referral for allogeneic stem cell transplantation evaluation, particularly in younger patients with good functional status.
- **Intermediate-1 and Low risk:** Consider more conservative, symptom-directed treatment with regular follow-up.
- Results are prognostic, not predictive of treatment response; clinical judgment and specialist consultation remain essential.

## How to Run
bash
python DIPSS-DIPSS\ Plus\ for\ Myelofibrosis/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Passamonti F, et al. A dynamic prognostic model to predict survival in primary myelofibrosis: a study by the IWG-MRT. Blood. 2010;115(9):1703-1708.
2. Gangat N, et al. DIPSS Plus: a refined Dynamic International Prognostic Scoring System for primary myelofibrosis that incorporates prognostic information from karyotype, platelet count, and transfusion status. J Clin Oncol. 2011;29(4):392-397.