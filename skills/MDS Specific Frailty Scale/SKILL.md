---
name: MDS Specific Frailty Scale
description: The 15-item MDS-specific frailty scale (FS-15) assesses frailty in patients with myelodysplastic syndromes using cumulative deficits across laboratory values, BMI, cancer history, IADL, fatigue, and gait speed to predict survival and treatment tolerance.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: fs15_score
    type: float
    description: The FS-15 frailty score (0-1), calculated as sum of deficit weights divided by sum of maximum possible weights
  - name: category
    type: string
    description: Frailty category - Robust (≤0.2), Intermediate (>0.2 to ≤0.4), or Most Frail (>0.4)
  - name: predicted_survival
    type: string
    description: Estimated actuarial survival based on FS-15 category
---

# MDS Specific Frailty Scale (FS-15)

## Description
The Revised 15-item MDS-specific frailty scale (FS-15) is a cumulative deficit frailty index developed specifically for patients with myelodysplastic syndromes (MDS). It was derived from the original 42-item MDS Frailty Index using Gradient Boosting Machine algorithms and SHAP values to identify the 15 most impactful variables. The FS-15 maintains prognostic potential comparable to the original 42-item index while being more clinically practical.

## Clinical Use Case
The FS-15 is used to:
- Assess frailty in patients newly diagnosed with MDS
- Predict overall survival independent of IPSS-R/IPSS-M
- Inform treatment decisions (supportive care vs. disease-modifying therapy)
- Predict treatment tolerance and adverse events with hypomethylating agents
- Assess risk of hospitalization and healthcare costs

## Calculation Steps

The FS-15 evaluates 15 items across laboratory, functional, and clinical domains:

| # | Item | Deficit Definition | Weight |
|---|------|-------------------|--------|
| 1 | RDW | Outside normal lab range | 2 |
| 2 | LDH | Outside normal lab range | 2 |
| 3 | WBC | Outside normal lab range | 1 |
| 4 | MCV | Outside normal lab range | 1 |
| 5 | Ferritin | Outside normal lab range | 1 |
| 6 | Reticulocyte count | Outside normal lab range | 1 |
| 7 | ALP | Outside normal lab range | 1 |
| 8 | ALT | Outside normal lab range | 1 |
| 9 | Total Bilirubin | >1.5x upper limit of normal | 1 |
| 10 | Creatinine Clearance | <60 mL/min: 0.5 (30-59), 1.0 (<30) | 1 |
| 11 | BMI | <18.5 or ≥30: 1.0; 25.0-29.9: 0.5 | 1 |
| 12 | Cancer History | Current or prior malignancy | 1 |
| 13 | IADL Cooking | Cannot independently plan/prepare/serve meals | 1 |
| 14 | Fatigue Score | ≥7: 1.0; 4-6: 0.5 | 1 |
| 15 | 4-m Walk Test | >6.67s: 1.0; 4.0-6.67s: 0.5 | 1 |

**Score Calculation:**
- FS-15 Score = Sum of deficit weights / Sum of maximum possible weights
- Allow up to 20% missing items (if <20% missing, divide by available items)
- Score range: 0 (no deficits) to 1 (maximum deficits)

## Interpretation

| FS-15 Score | Category | Predicted Actuarial Survival |
|-------------|----------|------------------------------|
| ≤ 0.2 | Robust | Best prognosis |
| >0.2 to ≤0.4 | Intermediate | ~37 months |
| >0.4 | Most Frail | ~18 months |

### Treatment Implications
- **Robust (≤0.2)**: May tolerate disease-modifying therapy well
- **Intermediate (0.2-0.4)**: Consider dose adjustments; monitor closely for toxicity
- **Most Frail (>0.4)**: Higher rates of treatment-related adverse events (febrile neutropenia, liver toxicity); lower response rates to HMAs; consider supportive care focus

## How to Run
bash
python "MDS Specific Frailty Scale/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Starkman R, Alibhai S, Wells RA, et al. An MDS-specific frailty index based on cumulative deficits adds independent prognostic information to clinical prognostic scoring. Leukemia. 2020;34:1394-1406.
2. Wan BA, Nazha A, Starkman R, et al. Revised 15-item MDS-specific frailty scale maintains prognostic potential. Leukemia. 2020;34:3434-3438.
3. Wang X, Qin T, Xu Z, et al. Prognostic value of the FS-15 frailty score in patients with myelodysplastic syndromes. Chin J Hematol. 2025;46(9):806-814.
4. Mozessohn L, Li Q, Liu N, et al. Impact of Frailty on Health Care Resource Utilization and Costs of Care in Myelodysplastic Syndromes. JCO Oncol Pract. 2023;19(4):e559-e569.