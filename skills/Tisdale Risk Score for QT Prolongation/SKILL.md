---
name: Tisdale Risk Score for QT Prolongation
description: Predicts risk of QT prolongation >500 msec in hospitalized patients
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: tisdale_score
    type: integer
    description: Total Tisdale Risk Score (0-21)
  - name: risk_category
    type: string
    description: Risk category (Low 0-6, Moderate 7-10, High 11-21)
---

# Tisdale Risk Score for QT Prolongation

## Description
The Tisdale Risk Score is a validated clinical prediction tool that estimates the risk of QTc interval prolongation (>500 ms or increase >60 ms from baseline) in hospitalized patients. It was developed and internally validated by Tisdale et al. (2013) and is specifically designed for inpatient settings.

## Clinical Use Case
This score should be used for hospitalized patients who are receiving QTc-prolonging medications to assess their risk of developing clinically significant QT prolongation and subsequent risk of Torsade de Pointes (TdP). It is particularly useful when:
- Initiating QT-prolonging drugs
- Adjusting doses of QT-prolonging drugs
- Evaluating patients with borderline QTc values
- Assessing patients with multiple QT-prolonging medication exposures

## Calculation Steps
The score is computed by summing points from the following variables:

| Variable | Points |
|---|---|
| Age ≥68 years | +1 |
| Female sex | +1 |
| On loop diuretic | +1 |
| Potassium ≤3.5 mEq/L | +2 |
| Admission QTc ≥450 msec | +2 |
| Admitted for acute myocardial infarction | +2 |
| Admitted for sepsis | +3 |
| Admitted for heart failure | +3 |
| 1 QTc-prolonging drug | +3 |
| ≥2 QTc-prolonging drugs | +6 |

Note: If receiving ≥2 QTc-prolonging drugs, the patient receives 6 points total (not 3+6=9).

## Interpretation
| Score Range | Risk Category | Clinical Significance |
|---|---|---|
| 0-6 | Low | Low probability of QT prolongation |
| 7-10 | Moderate | Moderate probability; close monitoring recommended |
| 11-21 | High | High probability; consider alternative agents, aggressive electrolyte repletion, and frequent ECG monitoring |

## How to Run
Execute the calculation script with the patient ID:
bash
python "Tisdale Risk Score for QT Prolongation/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Tisdale JE, et al. Development and validation of a risk score to predict QT interval prolongation in hospitalized patients. Circ Cardiovasc Qual Outcomes. 2013;6(4):479-487. doi:10.1161/CIRCOUTCOMES.113.000149
- MDCalc: https://www.mdcalc.com/calc/10293/tisdale-risk-score-qt-prolongation