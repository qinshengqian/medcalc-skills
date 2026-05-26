---
name: Memorial Sloan-Kettering Cancer Center (MSKCC/Motzer) Score for Metastatic Renal Cell Carcinoma (RCC)
description: Prognostic stratification for metastatic RCC into favorable, intermediate, or poor risk categories based on 5 clinical and laboratory criteria
inputs:
  - name: karnofsky_performance_status
    type: integer
    description: Karnofsky Performance Status percentage (0-100)
  - name: time_from_diagnosis_to_therapy_years
    type: float
    description: Time from initial RCC diagnosis to start of systemic therapy in years
  - name: hemoglobin
    type: float
    description: Hemoglobin value in g/dL
  - name: hemoglobin_lln
    type: float
    description: Lower limit of normal for hemoglobin in g/dL
  - name: corrected_calcium
    type: float
    description: Corrected serum calcium in mg/dL
  - name: calcium_uln
    type: float
    description: Upper limit of normal for corrected calcium in mg/dL
  - name: ldh
    type: float
    description: Lactate dehydrogenase value in U/L
  - name: ldh_uln
    type: float
    description: Upper limit of normal for LDH in U/L
outputs:
  - name: risk_factors_count
    type: integer
    description: Number of adverse prognostic risk factors (0-5)
  - name: risk_category
    type: string
    description: Risk category - Favorable, Intermediate, or Poor
  - name: median_overall_survival_months
    type: float
    description: Estimated median overall survival in months based on risk category
---

# Memorial Sloan-Kettering Cancer Center (MSKCC/Motzer) Score for Metastatic Renal Cell Carcinoma (RCC)

## Description
The MSKCC (Memorial Sloan-Kettering Cancer Center) or Motzer score is a validated prognostic model for patients with metastatic renal cell carcinoma. Originally developed in the cytokine therapy era and subsequently validated in the targeted therapy era, it stratifies patients into three risk categories based on five clinical and laboratory parameters assessed at the initiation of systemic therapy.

## Clinical Use Case
This score is used at the time of starting first-line systemic therapy for metastatic RCC to:
- Estimate prognosis and expected survival
- Guide selection of systemic therapy intensity
- Stratify patients for clinical trial eligibility
- Provide a framework for patient and family counseling

## Calculation Steps
Five adverse prognostic factors are evaluated. Each present factor receives 1 point:

1. **Karnofsky Performance Status < 80%**: Assessed clinically at treatment initiation
2. **Time from diagnosis to systemic therapy < 1 year**: Short disease-free interval from initial diagnosis to start of systemic therapy
3. **Hemoglobin below lower limit of normal (LLN)**: Lab value at baseline, compared to institutional reference range
4. **Corrected calcium above upper limit of normal (ULN)**: Serum calcium corrected for albumin, compared to institutional reference range
5. **LDH > 1.5 × upper limit of normal**: Lactate dehydrogenase exceeding 1.5 times the institutional upper limit

### Risk Stratification
| Score (Number of Risk Factors) | Risk Category | Median OS (months) |
|-------------------------------|---------------|-------------------|
| 0 | Favorable | ~30 |
| 1–2 | Intermediate | ~14 |
| 3–5 | Poor | ~5 |

## Interpretation
- **Favorable risk (0 factors)**: Best prognosis; candidates for standard first-line therapy with expectation of durable response
- **Intermediate risk (1–2 factors)**: Intermediate prognosis; most common category; standard first-line therapy appropriate
- **Poor risk (3–5 factors)**: Worst prognosis; may warrant more aggressive or experimental approaches

## How to Run

python scripts/main.py --patient_id <PATIENT_ID>


## References
1. Motzer RJ, et al. Survival and prognostic stratification of 670 patients with advanced renal cell carcinoma. J Clin Oncol. 1999;17(8):2530-2540.
2. Motzer RJ, et al. Sunitinib versus interferon alfa in metastatic renal-cell carcinoma. N Engl J Med. 2007;356(2):115-124.
3. Heng DY, et al. External validation and comparison with other models of the International Metastatic Renal-Cell Carcinoma Database Consortium prognostic model. Lancet Oncol. 2013;14(2):141-148.