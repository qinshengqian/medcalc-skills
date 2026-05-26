---
name: Prognosis Calculator for Relapsed/Refractory DLBCL
description: Estimates 2-year overall survival for patients with relapsed/refractory diffuse large B-cell lymphoma based on age at first progression and time to progression on frontline immunochemotherapy.
inputs:
  - name: age_at_relapse
    type: integer
    description: Age of the patient at the time of first progression or relapse (years, range 40-80)
  - name: time_to_progression_months
    type: integer
    description: Time from initiation of frontline immunochemotherapy to first progression or relapse (months)
outputs:
  - name: prognostic_points
    type: integer
    description: Total prognostic points (0-2)
  - name: risk_group
    type: string
    description: Risk category (Very Good, Intermediate, or Poor)
  - name: estimated_2yr_os
    type: string
    description: Estimated 2-year overall survival probability
---

# Prognosis Calculator for Relapsed/Refractory DLBCL

## Description
This prognostic tool was developed to provide prognostic information on survival at the time of first progression or relapse for patients with DLBCL who were treated with frontline R-CHOP or like anthracycline-based immunochemotherapy. The risk estimations were developed using data from N=1011 patients who progressed after frontline treatment on randomized clinical trials.

## Clinical Use Case
Used at the time of first relapse or progression in DLBCL patients who received frontline R-CHOP or similar anthracycline-based immunochemotherapy to estimate expected survival outcomes and guide salvage therapy decisions (e.g., autologous stem cell transplant vs. CAR-T therapy).

## Calculation Steps
1. Determine age at first progression or relapse (years)
2. Determine time to progression on frontline immunochemotherapy (months)
3. Assign prognostic points:
   - Age > 60 years: 1 point
   - Time to progression < 12 months: 1 point
4. Sum points to determine risk group:
   - 0 points: Very Good risk (2-year OS ~73%)
   - 1 point: Intermediate risk (2-year OS ~60%)
   - 2 points: Poor risk (2-year OS ~55%)

## Interpretation
- **Very Good (0 points):** Favorable prognosis with estimated 2-year OS of approximately 73%.
- **Intermediate (1 point):** Intermediate prognosis with estimated 2-year OS of approximately 60%.
- **Poor (2 points):** Poor prognosis with estimated 2-year OS of approximately 55%. These patients should be considered for more aggressive salvage approaches, including CAR-T cell therapy or clinical trials.

Note: Observed 2-year survival was higher than predicted by the model when applied to independent cohorts not treated on frontline clinical trials. Therapy selection in the relapsed/refractory setting may impact risk estimates.

## How to Run
bash
python Prognosis Calculator for Relapsed-Refractory DLBCL/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Maurer MJ et al. Age and Time to Progression Predict Overall Survival (OS) in Patients with Diffuse Large B-Cell Lymphoma (DLBCL) Who Progress Following Frontline Immunochemotherapy (IC). Blood 2019; 134 (Supplement_1): 400.
2. Maurer MJ et al. Relapsed/Refractory International Prognostic Index (R/R-IPI): An international prognostic calculator for relapsed/refractory diffuse large B-cell lymphoma. Am J Hematol. 2021;96(9):1094-1101.