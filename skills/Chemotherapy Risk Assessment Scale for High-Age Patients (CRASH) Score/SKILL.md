---
name: Chemotherapy Risk Assessment Scale for High-Age Patients (CRASH) Score
description: Assesses the individual risk of severe toxicity from chemotherapy in older patients by computing hematologic and nonhematologic subscores.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database.
outputs:
  - name: hematologic_score
    type: integer
    description: The hematologic subscore (0-4) based on diastolic BP, IADL, and LDH.
  - name: nonhematologic_score
    type: integer
    description: The nonhematologic subscore (0-6) based on ECOG PS, MMSE, and MNA.
  - name: combined_score
    type: integer
    description: The total CRASH score (sum of hematologic and nonhematologic subscores).
  - name: risk_category
    type: string
    description: Risk category for severe chemotherapy toxicity (Low / Medium-low / Medium-high / High).
---

# Chemotherapy Risk Assessment Scale for High-Age Patients (CRASH) Score

## Description
The CRASH Score is a validated tool that assesses the individual risk of severe (grade 3-4) toxicity from chemotherapy in older cancer patients (typically ≥70 years). It was developed by Dr. Martine Extermann and colleagues at the Moffitt Cancer Center. The score is split into two subscores — hematologic and nonhematologic — which can be used individually or combined for risk stratification.

## Clinical Use Case
Use this calculator when planning chemotherapy for an older adult (≥70 years) with cancer to predict the risk of severe treatment-related toxicity. It helps inform decisions about dose modifications, supportive care measures, and treatment intensity.

## Calculation Steps

### Hematologic Subscore
| Variable | Value | Points |
|---|---|---|
| Diastolic blood pressure | >72 mmHg | +1 |
| | ≤72 mmHg | 0 |
| IADL score | 10–25 | +1 |
| | 26–29 | 0 |
| Lactate dehydrogenase (LDH) | >459 U/L | +2 |
| | 0–459 U/L | 0 |

### Nonhematologic Subscore
| Variable | Value | Points |
|---|---|---|
| ECOG Performance Status | 3–4 | +2 |
| | 1–2 | +1 |
| | 0 | 0 |
| Mini Mental Status Exam (MMSE) | <30 | +2 |
| | 30 | 0 |
| Mini Nutritional Assessment (MNA) | <28 | +2 |
| | 28–30 | 0 |

### Combined Score
Combined Score = Hematologic Subscore + Nonhematologic Subscore

## Interpretation
| Combined Score | Risk Category |
|---|---|
| 0–3 | Low risk |
| 4–6 | Medium-low risk |
| 7–9 | Medium-high risk |
| 10+ | High risk |

- Higher scores indicate greater risk of severe chemotherapy toxicity.
- Consider dose modifications, alternative regimens, or enhanced supportive measures for medium-high and high risk patients.
- Address modifiable risk factors (nutritional status, blood pressure) where possible.

## Data Source Notes
- **Diastolic BP**: Retrieved from `vital_signs.diastolic_pressure`
- **LDH**: Retrieved from `laboratory_result` where `test_item_name` = 'Lactate dehydrogenase'
- **ECOG, IADL, MMSE, MNA**: Extracted from `examination_report.exam_conclusion` text field via pattern matching

## References
- Extermann M, et al. Predicting the risk of chemotherapy toxicity in older patients: The Chemotherapy Risk Assessment Scale for High-Age Patients (CRASH) Score. Cancer. 2012;118(6):1457-1466.
- mdcalc.com: Chemotherapy Risk Assessment Scale for High-Age Patients (CRASH) Score

## How to Run
bash
python "Chemotherapy Risk Assessment Scale for High-Age Patients (CRASH) Score/scripts/main.py" --patient_id <PATIENT_ID>

Optional overrides (use when geriatric assessment values are not found in EHR exam reports):
  --ecog <0-4>     ECOG Performance Status
  --iadl <8-29>    IADL score
  --mmse <0-30>    MMSE score
  --mna <0-30>     MNA score

Example:
python "Chemotherapy Risk Assessment Scale for High-Age Patients (CRASH) Score/scripts/main.py" --patient_id P001 --ecog 1 --iadl 25 --mmse 30 --mna 28
