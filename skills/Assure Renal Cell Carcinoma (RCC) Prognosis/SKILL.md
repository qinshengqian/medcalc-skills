---
name: Assure Renal Cell Carcinoma (RCC) Prognosis
description: Predicts survival and recurrence in intermediate and high risk localized renal cell carcinoma after surgical resection using the ASSURE model.
inputs:
  - name: age_at_diagnosis
    type: integer
    description: Age of the patient at the time of RCC diagnosis (years)
  - name: tumor_size_cm
    type: float
    description: Size of the primary tumor in centimeters
  - name: renal_histology
    type: string
    description: Renal histology subtype - one of Chromophobe, Papillary type I, Clear cell, Papillary type II/mixed papillary, Variant histology >25% clear cell, Variant histology <25% clear cell or unclassified
  - name: fuhrman_grade
    type: string
    description: Fuhrman nuclear grade - I-III or IV
  - name: coagulative_necrosis
    type: boolean
    description: Whether coagulative necrosis is present in the tumor specimen
  - name: regional_lymph_nodes
    type: boolean
    description: Whether regional lymph nodes are positive for metastasis
  - name: vascular_invasion
    type: boolean
    description: Whether vascular invasion is present (e.g., segmental vein/arteriole invasion, renal vein invasion, caval invasion)
  - name: sarcomatoid_features
    type: boolean
    description: Whether sarcomatoid features are present in the tumor
outputs:
  - name: assure_score
    type: integer
    description: Total ASSURE prognostic score (0-12)
  - name: risk_category
    type: string
    description: Risk category based on score - Low (0-3), Intermediate (4-6), or High (7-12)
---

# Assure Renal Cell Carcinoma (RCC) Prognosis

## Description
The ASSURE (Adjuvant Sorafenib or Sunitinib for Unfavorable Renal Carcinoma) model predicts survival and recurrence in intermediate and high risk localized renal cell carcinoma after surgical resection. It integrates clinicopathologic variables to stratify patients into risk categories that inform adjuvant therapy decisions, surveillance strategies, and clinical trial eligibility.

## Clinical Use Case
This calculator is used after nephrectomy for localized or locally advanced RCC to estimate the probability of recurrence and survival. It is particularly relevant for patients with intermediate-to-high risk features who may benefit from adjuvant therapy or intensified surveillance. It should be applied to patients with localized disease at the time of nephrectomy; for patients who subsequently develop metastases, the score reflects the underlying tumor biology and risk profile at the time of surgery.

## Calculation Steps
1. **Age at diagnosis**: Add 1 point if age ≥ 60 years
2. **Tumor size**: Add 1 point if >4 cm and ≤7 cm; add 2 points if >7 cm
3. **Renal histology**: Add 2 points for Papillary type II/mixed papillary; add 1 point for Variant histology >25% clear cell; add 2 points for Variant histology <25% clear cell or unclassified; 0 points for Clear cell, Chromophobe, or Papillary type I
4. **Fuhrman grade**: Add 1 point for grade I-III; add 2 points for grade IV
5. **Coagulative necrosis**: Add 1 point if present
6. **Regional lymph nodes**: Add 2 points if positive
7. **Vascular invasion**: Add 1 point if present (includes segmental vein/arteriole invasion, renal vein invasion, caval invasion)
8. **Sarcomatoid features**: Add 2 points if present
9. **Sum all points** to get the total ASSURE score
10. **Assign risk category**: Low risk (0-3), Intermediate risk (4-6), High risk (7-12)

## Interpretation
- **Low risk (0-3)**: Favorable prognosis; lower likelihood of recurrence; standard surveillance may be appropriate
- **Intermediate risk (4-6)**: Moderate risk of recurrence; consider adjuvant therapy trials and closer surveillance
- **High risk (7-12)**: Substantial risk of recurrence and cancer-specific mortality; adjuvant therapy and intensive surveillance recommended; clinical trial eligibility should be explored

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Correa AF, Jegede O, Haas NB, et al. Predicting recurrence and survival in intermediate and high risk localized renal cell carcinoma after surgical resection: Development and validation of the ASSURE model. J Clin Oncol. 2021;39(15_suppl):4550.
- MDCalc: Assure Renal Cell Carcinoma (RCC) Prognosis. https://www.mdcalc.com/calc/10621/assure-renal-cell-carcinoma-rcc-prognosis