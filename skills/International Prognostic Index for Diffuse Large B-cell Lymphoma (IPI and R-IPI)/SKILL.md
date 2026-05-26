---
name: International Prognostic Index for Diffuse Large B-cell Lymphoma (IPI and R-IPI)
description: Calculates the IPI and R-IPI scores for risk stratification in diffuse large B-cell lymphoma (DLBCL) based on age, LDH, ECOG performance status, Ann Arbor stage, and number of extranodal sites.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: ipi_score
    type: integer
    description: Total IPI score (0-5)
  - name: ipi_risk_category
    type: string
    description: IPI risk category (Low, Low-Intermediate, High-Intermediate, High)
  - name: r_ipi_score
    type: integer
    description: R-IPI score (0-5), same total as IPI
  - name: r_ipi_risk_category
    type: string
    description: R-IPI risk category (Very Good, Good, Poor)
---

# International Prognostic Index for Diffuse Large B-cell Lymphoma (IPI and R-IPI)

## Description
The International Prognostic Index (IPI) is a clinical tool used to predict prognosis in patients with diffuse large B-cell lymphoma (DLBCL). The Revised IPI (R-IPI) is a simplified version that re-stratifies patients into three risk groups.

## Clinical Use Case
Used at initial diagnosis of DLBCL to estimate overall survival and guide treatment discussions. Helps clinicians and patients understand prognosis before initiating therapy.

## Calculation Steps

### IPI Score (0-5 points, 1 point each):
1. **Age**: >60 years = 1 point
2. **Serum LDH**: Elevated (above upper limit of normal) = 1 point
3. **ECOG Performance Status**: ≥2 = 1 point
4. **Ann Arbor Stage**: III or IV = 1 point
5. **Extranodal Involvement**: >1 site = 1 point

### IPI Risk Categories:
| Score | Risk Category | 5-year OS (approx.) |
|-------|--------------|---------------------|
| 0-1   | Low          | ~73%                |
| 2     | Low-Intermediate | ~51%            |
| 3     | High-Intermediate | ~43%           |
| 4-5   | High         | ~26%                |

### R-IPI Risk Categories:
| Score | Risk Category | 5-year OS (approx.) |
|-------|--------------|---------------------|
| 0     | Very Good    | ~94%                |
| 1-2   | Good         | ~79%                |
| 3-5   | Poor         | ~47%                |

## Interpretation
- Higher IPI scores indicate worse prognosis
- R-IPI simplifies into three groups with more distinct survival differences
- IPI remains useful for clinical trial stratification and treatment decisions

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


Optional overrides (when EHR text extraction fails or prior assessment values are available):
bash
python scripts/main.py --patient_id <PATIENT_ID> --ecog <0-5> --stage <I|II|III|IV>



## References
1. The International Non-Hodgkin's Lymphoma Prognostic Factors Project. A predictive model for aggressive non-Hodgkin's lymphoma. N Engl J Med. 1993;329(14):987-994.
2. Sehn LH, et al. The revised International Prognostic Index (R-IPI) is a better predictor of outcome than the standard IPI for patients with diffuse large B-cell lymphoma treated with R-CHOP. Blood. 2007;109(5):1857-1861.