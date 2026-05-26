---
name: Glasgow Prognostic Score (GPS) for Cancer Outcomes
description: Assesses systemic inflammatory and nutritional status in cancer patients using CRP and albumin to predict overall survival and treatment outcomes.
inputs:
  - name: crp
    type: float
    description: C-reactive protein level in mg/L
  - name: albumin
    type: float
    description: Serum albumin level in g/dL
outputs:
  - name: gps_score
    type: integer
    description: Glasgow Prognostic Score (0, 1, or 2)
  - name: risk_category
    type: string
    description: Prognostic risk category based on the score
---

# Glasgow Prognostic Score (GPS) for Cancer Outcomes

## Description
The Glasgow Prognostic Score (GPS) is a simple, validated scoring system that combines C-reactive protein (CRP) and serum albumin to assess systemic inflammatory and nutritional status in cancer patients. It has been shown to be an independent prognostic factor for overall survival across multiple cancer types, including lymphoma.

## Clinical Use Case
The GPS is used at baseline to:
- Stratify patients into prognostic groups for overall survival
- Identify patients with a high inflammatory-nutritional burden who may have poorer treatment tolerance
- Guide discussions about prognosis and the need for more aggressive supportive care
- Complement other prognostic indices (e.g., IPI, NCCN-IPI) in DLBCL and other cancers

## Calculation Steps
1. Obtain serum CRP level (mg/L) and albumin level (g/dL)
2. Score each component:
   - **CRP**: Assign 1 point if CRP > 10 mg/L, otherwise 0
   - **Albumin**: Assign 1 point if Albumin < 3.5 g/dL, otherwise 0
3. Sum the points to obtain the GPS (range 0–2)

| CRP (mg/L) | Albumin (g/dL) | Score |
|------------|----------------|-------|
| ≤ 10       | ≥ 3.5          | 0     |
| > 10       | ≥ 3.5          | 1     |
| ≤ 10       | < 3.5          | 1     |
| > 10       | < 3.5          | 2     |

## Interpretation
- **GPS 0**: Low risk — favorable prognostic group; both inflammatory and nutritional markers are normal. Expected best overall survival.
- **GPS 1**: Intermediate risk — one marker abnormal; reflects either systemic inflammation or nutritional depletion. Intermediate survival outcomes.
- **GPS 2**: High risk — both markers abnormal; indicates significant inflammatory-nutritional burden. Worst overall survival. This group may benefit from more aggressive supportive care, nutritional intervention, and closer monitoring during treatment.

### Modified GPS (mGPS)
The modified GPS adjusts scoring so that patients with CRP ≤ 10 mg/L (regardless of albumin) all receive a score of 0:
- CRP ≤ 10 mg/L → Score 0 (regardless of albumin)
- CRP > 10 mg/L AND Albumin ≥ 3.5 g/dL → Score 1
- CRP > 10 mg/L AND Albumin < 3.5 g/dL → Score 2

## References
1. McMillan DC. The systemic inflammation-based Glasgow Prognostic Score: a decade of experience in patients with cancer. Cancer Metastasis Rev. 2013;32(3-4):317-330.
2. Proctor MJ, et al. A comparison of inflammation-based prognostic scores in patients with cancer. J Clin Oncol. 2011;29(15):2103-2109.
3. Kim Y, et al. Prognostic value of the Glasgow Prognostic Score in patients with diffuse large B-cell lymphoma. Ann Hematol. 2019;98(5):1181-1189.

## How to Run
bash
python "Glasgow Prognostic Score (GPS) for Cancer Outcomes/scripts/main.py" --patient_id <PATIENT_ID>
