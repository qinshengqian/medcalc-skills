---
name: Hematopoietic Cell Transplantation-specific Comorbidity Index (HCT-CI)
description: Predicts survival and non-relapse mortality after hematopoietic cell transplantation in patients with hematologic malignancies by scoring 17 comorbidity categories.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: hct_ci_score
    type: integer
    description: Total HCT-CI comorbidity score (sum of all category points)
  - name: risk_group
    type: string
    description: Risk stratification (Low: 0, Intermediate: 1-2, High: ≥3)
  - name: predicted_2yr_nrm
    type: string
    description: Predicted 2-year non-relapse mortality based on risk group
---

# Hematopoietic Cell Transplantation-specific Comorbidity Index (HCT-CI)

## Description
The HCT-CI is a validated comorbidity index specifically designed to predict non-relapse mortality and overall survival after hematopoietic cell transplantation (HCT). It comprises 17 comorbidity categories with weighted scoring (0, 1, 2, or 3 points each) that was derived from and validated in HCT recipients. It outperforms the Charlson Comorbidity Index in the transplant setting.

## Clinical Use Case
- Pre-transplant comorbidity assessment for patients with hematologic malignancies being considered for allogeneic or autologous HCT
- Quantifies comorbidity burden to estimate non-relapse mortality risk
- Informs shared decision-making regarding transplant candidacy and conditioning intensity

## Calculation Steps

The HCT-CI evaluates 17 comorbidity categories. For each, the highest applicable score is assigned:

| Comorbidity | Score | Criteria |
|---|---|---|
| Arrhythmia | 1 | Atrial fibrillation/flutter, sick sinus syndrome, or ventricular arrhythmias |
| Cardiac disease | 1 | CAD, CHF, MI, or EF ≤50% |
| Inflammatory bowel disease | 1 | Crohn disease or ulcerative colitis |
| Diabetes | 1 | Treated with insulin or oral hypoglycemics (diet-controlled = 0) |
| Cerebrovascular disease | 1 | CVA or TIA |
| Psychiatric disturbance | 1 | Depression or anxiety requiring psych consult or treatment |
| Hepatic dysfunction (mild) | 1 | Bilirubin >ULN to 1.5×ULN, or AST/ALT >ULN to 2.5×ULN |
| Obesity | 1 | BMI ≥35 kg/m² |
| Infection | 1 | Requiring continuation of antimicrobial therapy within 4 weeks before HCT |
| Rheumatologic disease | 1 | SLE, RA, polymyositis, mixed connective tissue disorder, or polymyalgia rheumatica |
| Peptic ulcer | 1 | Requiring treatment |
| Heart valve disease | 1 | Valvular disease (except mitral prolapse) |
| Substance abuse | 1 | Alcohol or drug abuse requiring treatment or counseling |
| Renal dysfunction | 2 | Serum creatinine >2 mg/dL, on dialysis, or prior renal transplant |
| Pulmonary dysfunction (moderate) | 2 | DLco and/or FEV₁ 66–80%, or dyspnea on slight activity |
| Pulmonary dysfunction (severe) | 3 | DLco and/or FEV₁ ≤65%, or dyspnea at rest or requiring oxygen |
| Hepatic dysfunction (severe) | 3 | Bilirubin >1.5×ULN, or AST/ALT >2.5×ULN (liver cirrhosis) |
| Prior solid tumor | 3 | Treated at any point in patient's history (except nonmelanoma skin cancer) |

**Total HCT-CI Score** = Sum of points from all categories

### Risk Stratification
- **Low risk** (score = 0): 2-year NRM ~14%
- **Intermediate risk** (score = 1–2): 2-year NRM ~21%
- **High risk** (score ≥ 3): 2-year NRM ~40%

## Interpretation
- Low-risk patients are generally good candidates for myeloablative conditioning
- Intermediate-risk patients may benefit from reduced-intensity conditioning
- High-risk patients have substantially increased non-relapse mortality; transplant should be carefully weighed against alternative therapies
- The index should be used in shared decision-making, NOT to categorically deny transplant

## References
1. Sorror ML, et al. Hematopoietic cell transplantation (HCT)-specific comorbidity index: a new tool for risk assessment before allogeneic HCT. Blood. 2005;106(8):2912-2919.
2. Sorror ML, et al. Comorbidity-age index: a clinical measure of biologic age before allogeneic hematopoietic cell transplantation. J Clin Oncol. 2014;32(33):3819-3826.

## How to Run
bash
python "Hematopoietic Cell Transplantation-specific Comorbidity Index (HCT-CI)/scripts/main.py" --patient_id <PATIENT_ID>
