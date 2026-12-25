---
name: IMDC (International Metastatic RCC Database Consortium) Risk Model for Metastatic Renal Cell Carcinoma
description: Stratifies survival prognosis in metastatic renal cell carcinoma (mRCC) based on 6 clinical and laboratory prognostic factors
inputs:
  - name: karnofsky_ps
    type: integer
    description: Karnofsky Performance Status score (0-100)
  - name: time_from_diagnosis_months
    type: float
    description: Time from initial RCC diagnosis to start of systemic therapy in months
  - name: hemoglobin
    type: float
    description: Hemoglobin value in g/dL
  - name: hemoglobin_lln
    type: float
    description: Lower limit of normal for hemoglobin in g/dL
  - name: corrected_calcium
    type: float
    description: Corrected calcium value in mg/dL
  - name: corrected_calcium_uln
    type: float
    description: Upper limit of normal for corrected calcium in mg/dL
  - name: neutrophils
    type: float
    description: Absolute neutrophil count in 10^9/L
  - name: neutrophils_uln
    type: float
    description: Upper limit of normal for neutrophils in 10^9/L
  - name: platelets
    type: float
    description: Platelet count in 10^3/uL
  - name: platelets_uln
    type: float
    description: Upper limit of normal for platelets in 10^3/uL
outputs:
  - name: risk_factors_count
    type: integer
    description: Number of adverse prognostic risk factors present (0-6)
  - name: risk_category
    type: string
    description: IMDC risk category (Favorable, Intermediate, or Poor)
  - name: risk_factors_present
    type: string
    description: List of risk factors that are present
---

# IMDC (International Metastatic RCC Database Consortium) Risk Model for Metastatic Renal Cell Carcinoma

## Description
The IMDC (International Metastatic RCC Database Consortium) Risk Model, also known as the Heng criteria, is a widely validated prognostic model for patients with metastatic renal cell carcinoma (mRCC). It was developed from a cohort of patients treated with targeted therapies and predicts overall survival based on 6 pre-treatment clinical and laboratory variables.

## Clinical Use Case
This calculator is used when a patient with clear cell or non-clear cell metastatic RCC is being evaluated for systemic therapy. It helps stratify patients into prognostic risk categories that guide treatment selection (e.g., combination immunotherapy vs. monotherapy) and inform survival expectations.

## Calculation Steps
1. Evaluate each of the 6 prognostic factors:
   - **Karnofsky Performance Status < 80%**: Score below 80% indicates worse functional status
   - **Time from diagnosis to systemic therapy < 1 year**: Diagnosis within 12 months of starting treatment
   - **Hemoglobin below the lower limit of normal (LLN)**: Anemia as defined by institutional reference ranges
   - **Corrected calcium above the upper limit of normal (ULN)**: Hypercalcemia as defined by institutional reference ranges
   - **Neutrophils above the ULN**: Neutrophilia as defined by institutional reference ranges
   - **Platelets above the ULN**: Thrombocytosis as defined by institutional reference ranges

2. Count the number of adverse risk factors present (0-6)

3. Assign risk category:
   - **Favorable**: 0 risk factors — Median OS ~43 months
   - **Intermediate**: 1-2 risk factors — Median OS ~22 months
   - **Poor**: 3-6 risk factors — Median OS ~8 months

## Interpretation
- **Favorable risk**: Patients may do well with single-agent VEGF inhibitors or combination immunotherapy; longest expected survival
- **Intermediate risk**: Most common category; combination immunotherapy (nivolumab + ipilimumab or pembrolizumab + axitinib) is preferred
- **Poor risk**: Worst prognosis; aggressive systemic therapy warranted; nivolumab + ipilimumab has shown particular benefit in this subgroup

## How to Run

python "IMDC (International Metastatic RCC Database Consortium) Risk Model for Metastatic Renal Cell Carcinoma/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Heng DY, Xie W, Regan MM, et al. Prognostic factors for overall survival in patients with metastatic renal cell carcinoma treated with vascular endothelial growth factor-targeted agents: results from a large, multicenter study. J Clin Oncol. 2009;27(34):5794-5799.
2. Heng DY, Xie W, Regan MM, et al. External validation and comparison with other models of the International Metastatic Renal-Cell Carcinoma Database Consortium prognostic model: a population-based study. Lancet Oncol. 2013;14(2):141-148.
3. Motzer RJ, Tannir NM, McDermott DF, et al. Nivolumab plus Ipilimumab versus Sunitinib in Advanced Renal-Cell Carcinoma. N Engl J Med. 2018;378(14):1277-1290.