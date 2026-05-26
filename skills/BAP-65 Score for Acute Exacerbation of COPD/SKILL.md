---
name: BAP-65 Score for Acute Exacerbation of COPD
description: Predicts in-hospital mortality and need for ICU/monitored bed in acute COPD exacerbation
inputs:
  - name: bun
    type: float
    description: Blood Urea Nitrogen in mg/dL
  - name: altered_mental_status
    type: boolean
    description: Whether the patient has altered mental status
  - name: pulse
    type: integer
    description: Heart rate in beats per minute
  - name: age
    type: integer
    description: Patient age in years
outputs:
  - name: bap65_score
    type: integer
    description: Total BAP-65 score (0-3)
  - name: mortality_risk
    type: string
    description: In-hospital mortality risk category
---

# BAP-65 Score for Acute Exacerbation of COPD

## Description
The BAP-65 Score is a simple clinical prediction rule used to estimate in-hospital mortality risk for patients admitted with an acute exacerbation of COPD. It also helps guide triage decisions regarding the need for ICU or monitored bed placement.

## Clinical Use Case
Use this score for patients admitted with acute exacerbation of COPD to:
- Estimate in-hospital mortality risk
- Guide triage to monitored vs. unmonitored bed
- Identify patients who may benefit from more aggressive monitoring and intervention

## Calculation Steps
The BAP-65 Score consists of 3 components, each worth 1 point:

| Component | Criteria | Points |
|-----------|----------|--------|
| **B** - BUN | BUN > 30 mg/dL | 1 |
| **A** - Altered Mental Status | Any alteration in mental status (confusion, lethargy, disorientation, coma) | 1 |
| **P-65** - Pulse & Age | Pulse > 109 bpm AND Age > 65 years | 1 |

**Total Score** = Sum of all components (range: 0-3)

## Interpretation

| Score | Risk Category | In-Hospital Mortality | Bed Recommendation |
|-------|--------------|----------------------|-------------------|
| 0 | Low | ~1.3% | Ward bed appropriate |
| 1 | Moderate | ~2.6% | Consider monitored bed |
| 2 | High | ~6.5% | Monitored bed recommended |
| 3 | Very High | ~14.4% | ICU admission strongly recommended |

## How to Run

python "BAP-65 Score for Acute Exacerbation of COPD/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Tabak YP, Sun X, Johannes RS, Gupta V, Shorr AF. Mortality and need for mechanical ventilation in acute exacerbations of chronic obstructive pulmonary disease: development and validation of a simple risk score. Arch Intern Med. 2009;169(17):1595-1602.
- Shorr AF, Sun X, Johannes RS, Yaitanes A, Tabak YP. Validation of a clinical score for assessing the risk of in-hospital mortality in acute exacerbations of COPD. Chest. 2011;140(3):708-715.