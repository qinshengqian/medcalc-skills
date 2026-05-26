---
name: LENT Prognostic Score for Malignant Pleural Effusion
description: Predicts survival in patients with malignant pleural effusion using pleural fluid LDH, ECOG performance status, neutrophil-to-lymphocyte ratio, and tumor type.
inputs:
  - name: pleural_fluid_ldh
    type: float
    description: Pleural fluid LDH level in U/L
  - name: ecog_status
    type: integer
    description: ECOG performance status (0-4)
  - name: nlr
    type: float
    description: Serum neutrophil-to-lymphocyte ratio from CBC
  - name: tumor_type
    type: string
    description: Primary tumor type category (Mesothelioma/Hematologic, Breast/Gynecologic/Renal, or Lung/Other)
outputs:
  - name: lent_score
    type: integer
    description: Total LENT score (0-7)
  - name: risk_category
    type: string
    description: Risk stratification (Low, Moderate, or High)
  - name: median_survival
    type: string
    description: Estimated median survival in days
---

# LENT Prognostic Score for Malignant Pleural Effusion

## Description
The LENT score is the first validated prognostic score for malignant pleural effusion (MPE). It predicts survival using four readily available clinical variables: pleural fluid LDH (L), ECOG performance status (E), neutrophil-to-lymphocyte ratio (N), and tumor type (T).

## Clinical Use Case
Use this score when a patient has a confirmed malignant pleural effusion and you need to estimate prognosis to guide management decisions, such as choosing between pleurodesis vs. indwelling pleural catheter.

## Calculation Steps
1. **Pleural fluid LDH**: <1,500 U/L = 0 points; ≥1,500 U/L = 1 point
2. **ECOG Performance Status**: 0 = 0 points; 1 = 1 point; 2 = 2 points; 3-4 = 3 points
3. **Neutrophil-to-Lymphocyte Ratio (NLR)**: <9 = 0 points; ≥9 = 1 point
4. **Tumor Type**: Mesothelioma or hematologic malignancy = 0 points; Breast, gynecologic cancer, or renal cell carcinoma = 1 point; Lung or any other cancer = 2 points
5. **Total Score**: Sum of all four components (range 0-7)

## Interpretation
| LENT Score | Risk Category | Median Survival |
|------------|---------------|-----------------|
| 0-1        | Low risk      | 319 days        |
| 2-4        | Moderate risk | 135 days        |
| 5-7        | High risk     | 54 days         |

Patients with high risk and low predicted survival may opt for permanent indwelling pleural catheter or therapeutic aspiration for minimizing hospital stay versus attempted pleurodesis.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Clive AO, et al. Development and validation of the LENT prognostic score for malignant pleural effusion. Thorax. 2014;69(12):1098-1104. doi:10.1136/thoraxjnl-2014-205285
- MDCalc: https://www.mdcalc.com/calc/4010/lent-prognostic-score-malignant-pleural-effusion