---
name: Charlson Comorbidity Index
description: Quantifies the cumulative burden of comorbid conditions to predict 10-year mortality and perioperative risk. Includes age-adjusted scoring.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query EHR data for comorbidities, age, and gender
outputs:
  - name: cci_score
    type: integer
    description: Total Charlson Comorbidity Index score (0-37+)
  - name: cci_components
    type: object
    description: Breakdown of individual comorbidity scores contributing to the total
  - name: mortality_risk
    type: string
    description: Interpretation of mortality risk based on total CCI score
---

# Charlson Comorbidity Index

## Description
The Charlson Comorbidity Index (CCI) is a validated prognostic tool that quantifies the cumulative burden of comorbid conditions in patients. It was originally developed to predict 10-year mortality in patients with cancer but is widely used in perioperative risk assessment, critical care, and population health studies. The index includes both comorbidity-specific weights and an age component.

## Clinical Use Case
The CCI is used when:
- Assessing overall comorbidity burden in patients being considered for surgery or major medical interventions
- Stratifying perioperative risk and communicating to surgical teams
- Evaluating long-term prognosis in patients with multiple chronic conditions
- Comparing burden of disease across patient populations

## Calculation Steps

### Step 1: Identify Comorbidities
Search diagnostic records for conditions mapped to CCI categories:
1. **Myocardial Infarction** (1 point) - I21.x, I25.2
2. **Congestive Heart Failure** (1 point) - I50.x
3. **Peripheral Vascular Disease** (1 point) - I73.x, I74.x, I75.x
4. **Cerebrovascular Disease** (2 points) - I64-I69, Z86.71-Z86.73, G45.x
5. **Chronic Pulmonary Disease** (1 point) - J40-J48
6. **Rheumatologic Disease** (1 point) - L10-L14, L40-L44, M05-M19, M45-M49
7. **Liver Disease** (1 point) - B15-B19, B33.0, B33.1, B33.2, B33.8, B33.9, K70-K77, Z94.4
8. **Diabetes** (1 point) - E10.x, E11.x without complications
9. **Diabetes with End-Organ Damage** (2 points) - E10.x with complications, E11.x with complications
10. **Hemiplegia** (2 points) - G81.x, G82.x
11. **Moderate/Severe Renal Disease / ESRD on Dialysis** (2-4 points)
    - Moderate/severe CKD: creatinine >3 mg/dL → 2 points
    - ESRD on dialysis: 4 points
12. **Cancer** (1 point) - C00-C80
13. **Leukemia** (2 points) - C91-C95
14. **Lymphoma** (2 points) - C81-C88, C89
15. **AIDS** (6 points) - B20-B24

### Step 2: Calculate Age Component
- Age < 50: 0 points
- Each decade above 50: +1 point (e.g., age 50-59: +1, age 70-79: +3, age 80-89: +4)

### Step 3: Sum All Components
Total CCI = Sum of comorbidity points + Age points

## Interpretation
| CCI Score | 10-Year Mortality Risk |
|-----------|----------------------|
| 0         | ~6%                  |
| 1         | ~13%                 |
| 2         | ~22%                 |
| 3         | ~33%                 |
| ≥4        | >50%                 |

Higher scores indicate greater comorbidity burden and worse prognosis. In perioperative contexts, CCI scores ≥6 are associated with significantly increased postoperative mortality and morbidity.

## References
- Charlson ME, et al. A new method of classifying prognostic comorbidity in longitudinal studies: Development and validation. J Chronic Dis. 1987;40(5):373-383.
- Charlson ME, et al. Validation of a comorbidity index in the US Medicaid population. J Clin Epidemiol. 1994;47(11):1245-1251.
- Omran HE, et al. Charlson comorbidity index and survival outcomes in patients with colorectal cancer. Surg Endosc. 2016.

## How to Run
```bash
python "Charlson Comorbidity Index/scripts/main.py" --patient_id <PATIENT_ID>
```