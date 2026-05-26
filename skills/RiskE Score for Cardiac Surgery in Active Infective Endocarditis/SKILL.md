---
name: RiskE Score for Cardiac Surgery in Active Infective Endocarditis
description: Predicts perioperative in-hospital mortality in patients with active left-sided infective endocarditis undergoing cardiac surgery.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for clinical data.
outputs:
  - name: riske_score
    type: integer
    description: Total RiskE Score (range 0-68)
  - name: predicted_mortality
    type: string
    description: Predicted in-hospital postoperative mortality category based on the RiskE Score
---

# RiskE Score for Cardiac Surgery in Active Infective Endocarditis

## Description
The RiskE Score is a validated risk stratification tool developed by Olmos et al. (2017) specifically for patients with active left-sided infective endocarditis (IE) undergoing cardiac surgery. It predicts in-hospital postoperative mortality by incorporating endocarditis-specific variables not captured by general cardiac surgery risk scores.

## Clinical Use Case
This score is used when a patient with active left-sided infective endocarditis is being considered for surgical intervention. It helps clinicians:
- Estimate perioperative mortality risk
- Counsel patients and families about surgical risks
- Guide multidisciplinary decision-making regarding timing and appropriateness of surgery

## Calculation Steps
The RiskE Score is calculated by summing points from 8 clinical variables:

| Variable | Criteria | Points |
|---|---|---|
| Age | ≤51 years | 0 |
| | 52–63 years | +9 |
| | 64–72 years | +13 |
| | ≥73 years | +14 |
| Prosthetic endocarditis | Yes | +6 |
| | No | 0 |
| Virulent microorganism | S. aureus or fungi | +9 |
| | No | 0 |
| Septic shock | Yes | +7 |
| | No | 0 |
| Thrombocytopenia | Platelets <150,000/mm³ | +7 |
| | No | 0 |
| Acute renal insufficiency | Yes | +5 |
| | No | 0 |
| Cardiogenic shock | Yes | +15 |
| | No | 0 |
| Periannular complications | Abscess, pseudoaneurysm, fistula, or prosthetic dehiscence | +5 |
| | No | 0 |

### Data Sources from EHR
- **Age**: From `examination_report.patient_age` or `patient_information.birth_date`
- **Prosthetic endocarditis**: From `examination_report.exam_findings` (search for prosthetic valve references) and `diagnostic_record.diagnosis_name`
- **Virulent organism**: From `laboratory_result` where `test_item_name` contains organism identification
- **Septic shock**: From `diagnostic_record.diagnosis_name` (search for septic shock)
- **Thrombocytopenia**: From `laboratory_result` where `test_item_name` = 'Platelet Count'; value < 150,000/mm³
- **Acute renal insufficiency**: From `diagnostic_record.diagnosis_name` (AKI) and `laboratory_result` (elevated creatinine)
- **Cardiogenic shock**: From `diagnostic_record.diagnosis_name` and `vital_signs` (hypotension)
- **Periannular complications**: From `examination_report.exam_findings` (search for abscess, pseudoaneurysm, fistula, dehiscence)

## Interpretation
- **Score 0–9**: Low risk (~3–5% mortality)
- **Score 10–19**: Intermediate risk (~10–15% mortality)
- **Score 20–29**: High risk (~25–30% mortality)
- **Score ≥30**: Very high risk (~40–50% mortality)

A multidisciplinary approach including input from cardiology, imaging, cardiothoracic surgery, and infectious diseases, which incorporates patient goals of care, is warranted in deciding whether to operate or not.

## How to Run
bash
python RiskE\ Score\ for\ Cardiac\ Surgery\ in\ Active\ Infective\ Endocarditis/scripts/main.py --patient_id <PATIENT_ID>


## References
- Olmos C, et al. Risk score for cardiac surgery in active left-sided infective endocarditis. Heart. 2017;103(23):1923-1930. doi:10.1136/heartjnl-2016-310894
- MDCalc: RiskE Score for Cardiac Surgery in Active Infective Endocarditis. https://www.mdcalc.com/calc/10209/riske-score-cardiac-surgery-active-infective-endocarditis