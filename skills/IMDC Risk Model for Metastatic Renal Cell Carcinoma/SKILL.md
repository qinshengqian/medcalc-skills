---
name: IMDC (International Metastatic RCC Database Consortium) Risk Model for Metastatic Renal Cell Carcinoma
description: Predicts survival in patients with metastatic renal cell carcinoma treated with systemic therapy (also known as Heng criteria). Classifies patients into favorable, intermediate, or poor risk groups based on 6 prognostic factors.
inputs:
  - name: time_from_diagnosis_to_systemic_therapy_less_than_1_year
    type: boolean
    description: Whether less than 1 year has elapsed from diagnosis to start of systemic therapy
  - name: karnofsky_performance_status_less_than_80
    type: boolean
    description: Whether Karnofsky Performance Status is below 80% (equivalent to ECOG ≥2)
  - name: hemoglobin_below_lln
    type: boolean
    description: Whether hemoglobin is below the lower limit of normal (per lab reference)
  - name: corrected_calcium_above_uln
    type: boolean
    description: Whether corrected calcium is above the upper limit of normal (per lab reference)
  - name: neutrophils_above_uln
    type: boolean
    description: Whether absolute neutrophil count is above the upper limit of normal (per lab reference)
  - name: platelets_above_uln
    type: boolean
    description: Whether platelet count is above the upper limit of normal (per lab reference)
outputs:
  - name: imdc_score
    type: integer
    description: Total number of adverse prognostic factors (0-6)
  - name: risk_group
    type: string
    description: Risk category - Favorable (0 points), Intermediate (1-2 points), or Poor (≥3 points)
  - name: median_overall_survival_months
    type: float
    description: Estimated median overall survival in months based on risk group
---

# IMDC (International Metastatic RCC Database Consortium) Risk Model for Metastatic Renal Cell Carcinoma

## Description
The IMDC (International Metastatic RCC Database Consortium) Risk Model, also known as the Heng criteria, is a validated prognostic tool that predicts survival in patients with metastatic renal cell carcinoma (mRCC) who are treated with systemic therapy. It uses six baseline clinical and laboratory factors to stratify patients into three risk groups.

## Clinical Use Case
- Used for patients with confirmed metastatic renal cell carcinoma (mRCC) who are about to receive systemic therapy
- Helps guide treatment selection (e.g., ipilimumab + nivolumab for intermediate/poor risk; pazopanib or sunitinib for favorable risk per NCCN guidelines)
- Provides prognostic information for patient counseling

## Calculation Steps
1. Assess each of the 6 prognostic factors at baseline (start of systemic therapy):
   - **Time from diagnosis to systemic therapy < 1 year**: Yes = 1 point (always relative to first-line therapy)
   - **Karnofsky Performance Status < 80%**: Yes = 1 point (equivalent to ECOG ≥2)
   - **Hemoglobin < lower limit of normal**: Yes = 1 point (use lab-specific reference range; typically ~12 g/dL for women, ~13.5 g/dL for men)
   - **Corrected calcium > upper limit of normal**: Yes = 1 point (always correct calcium for albumin before scoring; typical ULN ~10.2 mg/dL)
   - **Neutrophils > upper limit of normal**: Yes = 1 point (typical ULN ~7.0 ×10⁹/L)
   - **Platelets > upper limit of normal**: Yes = 1 point (typical ULN ~400 ×10⁹/L)
2. Sum points across all 6 factors to obtain total IMDC score (0-6)
3. Assign risk group:
   - **0 points** → Favorable risk (median OS ~43.2 months)
   - **1-2 points** → Intermediate risk (median OS ~22.5 months)
   - **≥3 points** → Poor risk (median OS ~7.3 months)

## Interpretation
| Risk Group | IMDC Score | Median Overall Survival |
|------------|-----------|----------------------|
| Favorable  | 0         | ~43.2 months         |
| Intermediate | 1-2     | ~22.5 months         |
| Poor       | ≥3        | ~7.3 months          |

## Important Notes
- Can only be applied to patients with metastatic RCC receiving systemic therapy
- Use baseline factors at the start date of the current line of systemic therapy
- The "time from diagnosis to systemic therapy" criterion is always relative to first-line therapy
- Always correct calcium for low albumin before scoring
- Use limits of normal set by the laboratory performing the tests
- ECOG Performance Status ≥2 is equivalent to Karnofsky <80%

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
1. Heng DY, Xie W, Regan MM, et al. Prognostic factors for overall survival in patients with metastatic renal cell carcinoma treated with vascular endothelial growth factor-targeted agents: results from a large, multicenter study. J Clin Oncol. 2009;27(34):5794-5799.
2. Heng DY, Xie W, Regan MM, et al. External validation and comparison with other models of the International Metastatic Renal-Cell Carcinoma Database Consortium prognostic model: a population-based study. Lancet Oncol. 2013;14(2):141-148.
3. Ko JJ, Xie W, Kroeger N, et al. The International Metastatic Renal Cell Carcinoma Database Consortium model as a prognostic tool in patients with metastatic renal cell carcinoma previously treated with first-line targeted therapy: a population-based study. Lancet Oncol. 2015;16(3):293-300.