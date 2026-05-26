---
name: Modified Glasgow Prognostic Score (mGPS) for Cancer Outcomes
description: Assesses systemic inflammatory and nutritional status in cancer patients using CRP and albumin with modified scoring that reflects the prognostic primacy of inflammation over hypoalbuminemia alone.
inputs:
  - name: crp
    type: float
    description: C-reactive protein level in mg/L
  - name: albumin
    type: float
    description: Serum albumin level in g/dL
outputs:
  - name: mgps_score
    type: integer
    description: Modified Glasgow Prognostic Score (0, 1, or 2)
  - name: risk_category
    type: string
    description: Prognostic risk category based on the score
---

# Modified Glasgow Prognostic Score (mGPS) for Cancer Outcomes

## Description
The Modified Glasgow Prognostic Score (mGPS) is a validated scoring system that combines C-reactive protein (CRP) and serum albumin to assess systemic inflammatory and nutritional status in cancer patients. It modifies the original GPS by recognizing that hypoalbuminemia without an inflammatory response (i.e., CRP ≤ 10 mg/L) does not carry the same adverse prognostic significance. In mGPS, patients with normal CRP are assigned a score of 0 regardless of albumin level.

## Clinical Use Case
The mGPS is used at baseline to:
- Stratify cancer patients into prognostic groups for overall survival
- Identify patients with a high inflammatory-nutritional burden who may have poorer treatment tolerance
- Guide discussions about prognosis and the need for more aggressive supportive care
- Complement other prognostic indices and staging systems
- Help prioritize nutritional intervention intensity

## Calculation Steps
1. Obtain serum CRP level (mg/L) and albumin level (g/dL)
2. Apply the modified scoring:
   - **CRP ≤ 10 mg/L** → Score 0 (regardless of albumin)
   - **CRP > 10 mg/L AND Albumin ≥ 3.5 g/dL** → Score 1
   - **CRP > 10 mg/L AND Albumin < 3.5 g/dL** → Score 2

| CRP (mg/L) | Albumin (g/dL) | Score |
|------------|----------------|-------|
| ≤ 10       | Any            | 0     |
| > 10       | ≥ 3.5          | 1     |
| > 10       | < 3.5          | 2     |

## Interpretation
- **mGPS 0**: Low risk — no evidence of systemic inflammatory response. Favorable prognostic group with expected best overall survival. Standard treatment and monitoring are appropriate.
- **mGPS 1**: Intermediate risk — systemic inflammation present (elevated CRP) but nutritional reserves adequate (normal albumin). Intermediate survival outcomes. Consider closer monitoring during treatment.
- **mGPS 2**: High risk — both systemic inflammation and nutritional depletion present. Worst overall survival across cancer types. This group may benefit from more aggressive supportive care, nutritional intervention, and closer monitoring during treatment.

## Key Difference from Original GPS
In the original GPS, patients with CRP ≤ 10 mg/L but albumin < 3.5 g/dL receive a score of 1. The mGPS assigns these patients a score of 0, recognizing that low albumin without systemic inflammation may reflect non-inflammatory causes (e.g., hydration status, liver disease) and does not independently confer the same adverse prognosis.

## References
1. McMillan DC. The systemic inflammation-based Glasgow Prognostic Score: a decade of experience in patients with cancer. Cancer Metastasis Rev. 2013;32(3-4):317-330.
2. Proctor MJ, et al. A comparison of inflammation-based prognostic scores in patients with cancer. J Clin Oncol. 2011;29(15):2103-2109.
3. McMillan DC. An inflammation-based prognostic score and its role in the nutrition-based management of patients with cancer. Proc Nutr Soc. 2008;67(3):257-262.

## How to Run
bash
python "Modified Glasgow Prognostic Score (mGPS) for Cancer Outcomes/scripts/main.py" --patient_id <PATIENT_ID>