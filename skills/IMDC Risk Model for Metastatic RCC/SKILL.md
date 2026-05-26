---
name: IMDC (International Metastatic RCC Database Consortium) Risk Model for Metastatic Renal Cell Carcinoma
description: Predicts survival in patients with metastatic renal cell carcinoma treated with systemic therapy (also known as Heng criteria)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
  - name: time_from_diagnosis_to_treatment_less_than_1_year
    type: boolean
    description: Whether time from diagnosis to start of systemic therapy is less than 1 year
  - name: ecog_performance_status
    type: integer
    description: ECOG performance status (0-5)
  - name: hemoglobin
    type: float
    description: Hemoglobin level in g/dL
  - name: hemoglobin_lln
    type: float
    description: Lower limit of normal for hemoglobin in g/dL
  - name: corrected_calcium
    type: float
    description: Corrected calcium level in mg/dL
  - name: calcium_uln
    type: float
    description: Upper limit of normal for calcium in mg/dL
  - name: neutrophils
    type: float
    description: Absolute neutrophil count in x10^9/L
  - name: neutrophils_uln
    type: float
    description: Upper limit of normal for neutrophils in x10^9/L
  - name: platelets
    type: float
    description: Platelet count in x10^9/L
  - name: platelets_uln
    type: float
    description: Upper limit of normal for platelets in x10^9/L
outputs:
  - name: risk_factor_count
    type: integer
    description: Number of adverse prognostic risk factors (0-6)
  - name: risk_group
    type: string
    description: IMDC risk group (Favorable, Intermediate, Poor)
  - name: median_overall_survival_months
    type: float
    description: Estimated median overall survival in months based on risk group
  - name: two_year_survival_rate
    type: float
    description: Estimated 2-year overall survival rate based on risk group
---

# IMDC (International Metastatic RCC Database Consortium) Risk Model for Metastatic Renal Cell Carcinoma

## Description
The IMDC (International Metastatic RCC Database Consortium) Risk Model, also known as the Heng criteria, is a validated prognostic model for patients with metastatic renal cell carcinoma (mRCC) who are treated with systemic therapy. It uses six clinical and laboratory factors to stratify patients into three risk groups with distinct survival outcomes.

## Clinical Use Case
This model is used to:
- Estimate prognosis for patients with metastatic RCC starting systemic therapy
- Guide treatment selection (e.g., immunotherapy combinations vs. monotherapy)
- Stratify patients in clinical trials
- Counsel patients about expected disease course

## Calculation Steps
1. Evaluate each of the 6 IMDC risk factors:
   - Time from diagnosis to start of systemic therapy < 1 year
   - ECOG Performance Status ≥ 2 (or Karnofsky < 80)
   - Hemoglobin below lower limit of normal (LLN)
   - Corrected calcium above upper limit of normal (ULN)
   - Neutrophil count above ULN
   - Platelet count above ULN
2. Count the number of adverse risk factors present (0-6)
3. Assign risk group:
   - Favorable: 0 risk factors
   - Intermediate: 1-2 risk factors
   - Poor: 3-6 risk factors

## Interpretation
| Risk Group | Risk Factors | Median OS (months) | 2-Year OS Rate |
|------------|-------------|-------------------|----------------|
| Favorable  | 0           | 43.2              | 75%            |
| Intermediate | 1-2       | 22.5              | 53%            |
| Poor       | 3-6         | 7.8               | 7%             |

These survival estimates are based on the original IMDC validation cohort of patients treated with targeted therapy (VEGF inhibitors). Outcomes with modern immunotherapy combinations may differ.

## References
1. Heng DY, et al. Prognostic factors for overall survival in patients with metastatic renal cell carcinoma treated with vascular endothelial growth factor-targeted agents: results from a large, multicenter study. J Clin Oncol. 2009;27(34):5794-5799.
2. Heng DY, et al. External validation and comparison with other models of the International Metastatic Renal-Cell Carcinoma Database Consortium prognostic model: a population-based study. Lancet Oncol. 2013;14(2):141-148.
3. Motzer RJ, et al. ICPI-based combinations in metastatic renal cell carcinoma: updated survival outcomes. J Clin Oncol. 2023.

## How to Run
bash
python IMDC Risk Model for Metastatic RCC/scripts/main.py --patient_id <PATIENT_ID>
