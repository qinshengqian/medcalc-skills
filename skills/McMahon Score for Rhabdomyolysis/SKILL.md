---
name: McMahon Score for Rhabdomyolysis
description: Predicts mortality or need for renal replacement therapy (RRT) in rhabdomyolysis patients
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: sex
    type: string
    description: Patient sex (Male/Female)
  - name: initial_creatinine
    type: float
    description: Initial creatinine in mg/dL on admission
  - name: initial_calcium
    type: float
    description: Initial calcium in mg/dL on admission
  - name: initial_bicarbonate
    type: float
    description: Initial bicarbonate (CO2) in mEq/L on admission
  - name: initial_phosphate
    type: float
    description: Initial phosphate/phosphorus in mg/dL on admission
  - name: cpk
    type: float
    description: Initial CPK (CK) in U/L on admission
  - name: rhabdo_cause
    type: string
    description: Cause of rhabdomyolysis; favorable causes include seizures, syncope, exercise, statins, or myositis
outputs:
  - name: mcmahon_score
    type: float
    description: Total McMahon Score (range 0-19)
  - name: risk_category
    type: string
    description: Risk category (Low risk <6, High risk >=6)
---

# McMahon Score for Rhabdomyolysis

## Description
The McMahon Score is a risk prediction tool for patients with rhabdomyolysis (CPK >5,000 U/L within 72 hours of admission). It predicts the risk of renal replacement therapy (RRT) or in-hospital mortality.

## Clinical Use Case
Use in patients ≥18 years old with rhabdomyolysis. Do not use in patients with pre-existing end-stage renal disease or with elevated CPK due to myocardial infarction.

## Calculation Steps
The score is calculated by summing points from the following variables:

| Variable | Criteria | Points |
|---|---|---|
| Age | ≤50 | 0 |
| | 51-70 | +1.5 |
| | 71-80 | +2.5 |
| | >80 | +3 |
| Sex | Male | 0 |
| | Female | +1 |
| Initial Creatinine | <1.4 mg/dL | 0 |
| | 1.4-2.2 mg/dL | +1.5 |
| | >2.2 mg/dL | +3 |
| Initial Calcium | ≥7.5 mg/dL | 0 |
| | <7.5 mg/dL | +2 |
| Initial CPK | ≤40,000 U/L | 0 |
| | >40,000 U/L | +2 |
| Cause | Seizures/syncope/exercise/statins/myositis | 0 |
| | Other causes | +3 |
| Initial Phosphate | <4.0 mg/dL | 0 |
| | 4.0-5.4 mg/dL | +1.5 |
| | >5.4 mg/dL | +3 |
| Initial Bicarbonate | ≥19 mEq/L | 0 |
| | <19 mEq/L | +2 |

## Interpretation
- **Score < 6**: Low risk — ~3% risk of death or AKI requiring RRT. Recommend usual care.
- **Score ≥ 6**: High risk — Significantly elevated risk of RRT or death. Renal protective therapies should be considered irrespective of admission CPK.
- **Score > 10**: Very high risk — 52-61% risk of RRT or death.

## References
- McMahon GM, Zeng X, Waikar SS. A Risk Prediction Score for Kidney Failure or Mortality in Rhabdomyolysis. JAMA Intern Med. 2013;173(17):1571-1578.

## How to Run
bash
python "McMahon Score for Rhabdomyolysis/scripts/main.py" --patient_id <PATIENT_ID>
