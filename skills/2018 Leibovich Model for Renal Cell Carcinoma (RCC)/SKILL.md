---
name: 2018 Leibovich Model for Renal Cell Carcinoma (RCC)
description: Predicts progression-free and cancer-specific survival in patients with non-metastatic clear cell renal cell carcinoma (ccRCC) after nephrectomy by integrating tumor size, ISUP grade, necrosis, pathologic T stage, and nodal status. Falls back to IMDC (Heng) criteria for metastatic (M1) disease.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database for pathology and staging data.
outputs:
  - name: leibovich_score
    type: integer
    description: The total Leibovich score (0-14) summing points from all five components. Only returned for M0 patients.
  - name: risk_group
    type: string
    description: Risk stratification category. For M0: Leibovich (Low: 0-4, Intermediate: 5-7, High: 8-14). For M1: IMDC (Favorable, Intermediate, Poor).
  - name: metastatic_status
    type: string
    description: Whether metastatic disease (M1) was detected (M0 or M1).
  - name: imdc_risk_factors
    type: integer
    description: Number of IMDC risk factors present. Only returned for M1 patients.
---

# 2018 Leibovich Model for Renal Cell Carcinoma (RCC)

## Description
The 2018 Leibovich Model is a validated prognostic tool for patients with non-metastatic clear cell renal cell carcinoma (ccRCC) who have undergone nephrectomy. It integrates clinical, surgical, and pathologic factors to predict progression-free survival (PFS) and cancer-specific survival (CSS). The model was developed and validated at Mayo Clinic and represents an update to the original 2003 Leibovich score.

## Clinical Use Case
This calculator is used after radical or partial nephrectomy for clear cell RCC to:
- Estimate the risk of disease progression
- Predict cancer-specific survival outcomes
- Guide surveillance intensity
- Inform adjuvant therapy decisions, including immunotherapy
- Support prognosis counseling
- Identify candidates for clinical trials

## Calculation Steps
The 2018 Leibovich score for ccRCC is calculated by summing points from five components:

### 1. Tumor Size (maximum dimension)
| Size | Points |
|------|--------|
| ≤4.0 cm | 0 |
| 4.1–7.0 cm | 2 |
| >7.0 cm | 3 |

### 2. ISUP/WHO Grade
| Grade | Points |
|-------|--------|
| 1 | 0 |
| 2 | 1 |
| 3 | 2 |
| 4 | 3 |

### 3. Coagulative Tumor Necrosis
| Presence | Points |
|----------|--------|
| Absent | 0 |
| Present | 3 |

### 4. Pathologic T Stage
| Stage | Points |
|-------|--------|
| pT1 | 0 |
| pT2 | 1 |
| pT3a | 2 |
| pT3b/pT4 | 3 |

### 5. Pathologic N Stage
| Stage | Points |
|-------|--------|
| pN0 | 0 |
| pN1 | 3 |

### Total Score and Risk Groups
| Score Range | Risk Group |
|-------------|------------|
| 0–4 | Low |
| 5–7 | Intermediate |
| 8–14 | High |

## Important: Metastatic Disease Check
The 2018 Leibovich Model is validated **only for non-metastatic (M0) clear cell RCC**. If metastatic disease (M1) is detected on imaging or in diagnostic records, the Leibovich score is NOT applicable. In such cases, the script automatically falls back to the **IMDC (International Metastatic RCC Database Consortium / Heng) criteria** for prognostic stratification.

### IMDC (Heng) Criteria for Metastatic RCC
The IMDC model uses 6 adverse prognostic factors:
1. **Time from diagnosis to systemic therapy < 1 year**
2. **Karnofsky Performance Status < 80%** (≈ ECOG ≥ 2)
3. **Hemoglobin below lower limit of normal (LLN)**
4. **Corrected calcium above upper limit of normal (ULN)**
5. **Absolute neutrophil count above ULN**
6. **Platelet count above ULN**

| Risk Factors | Risk Group | Median OS | 2-Year OS |
|--------------|------------|-----------|----------|
| 0 | Favorable | 43 months | ~75% |
| 1–2 | Intermediate | 23 months | ~45% |
| 3–6 | Poor | 8 months | ~15% |

## Interpretation
### For Non-Metastatic (M0) Disease — Leibovich Score
- **Low Risk (0–4)**: Favorable prognosis with low likelihood of progression; standard surveillance protocols are appropriate.
- **Intermediate Risk (5–7)**: Moderate risk of progression; closer surveillance may be warranted; consider adjuvant therapy in the context of clinical trials.
- **High Risk (8–14)**: Substantial risk of disease progression and cancer-specific mortality; aggressive surveillance and consideration of adjuvant systemic therapy or clinical trial enrollment are recommended.

### For Metastatic (M1) Disease — IMDC Risk Group
- **Favorable (0 factors)**: Best prognosis among metastatic patients; consider cytoreductive nephrectomy if appropriate; systemic therapy with immune checkpoint inhibitor combinations.
- **Intermediate (1–2 factors)**: Standard first-line systemic therapy (e.g., pembrolizumab + axitinib, nivolumab + ipilimumab for intermediate/poor).
- **Poor (3–6 factors)**: Worst prognosis; nivolumab + ipilimumab is preferred per CheckMate 214; clinical trial enrollment strongly recommended.

## How to Run
To calculate the 2018 Leibovich score for a specific patient, run the following command:

bash
python "2018 Leibovich Model for Renal Cell Carcinoma (RCC)/scripts/main.py" --patient_id <PATIENT_ID>

If the ISUP/WHO grade cannot be extracted from the EHR (e.g., only Fuhrman grade is documented), provide it as a fallback:

bash
python "2018 Leibovich Model for Renal Cell Carcinoma (RCC)/scripts/main.py" --patient_id <PATIENT_ID> --isup_grade 3

Note: Fuhrman Nuclear Grade maps to ISUP/WHO Grade as follows: I→1, II→2, III→3, IV→4.

The script will:
1. Query the EHR database for the patient's nephrectomy pathology report, diagnostic records, and admission record data
2. Extract tumor size, ISUP grade, necrosis status, pT stage, and pN stage from all available text sources
3. Use --isup_grade as a fallback if ISUP grade cannot be extracted from the EHR
4. Calculate the Leibovich score and assign the risk group
5. Output the results in JSON format

## References
- Leibovich BC, Blute ML, Cheville JC, et al. Predicting progression-free and cancer-specific survival after nephrectomy for clear cell renal cell carcinoma: an updated tool. J Urol. 2018;199(3):616-623. doi:10.1016/j.juro.2017.09.020
- Schmeusser BN, et al. 2018 Leibovich prognostic model for renal cell carcinoma: Performance in a large population with special consideration of Black race. Cancer. 2024;130(5):735-744. doi:10.1002/cncr.35037
- https://www.mdcalc.com/calc/10595/2018-leibovich-model-renal-cell-carcinoma-rcc