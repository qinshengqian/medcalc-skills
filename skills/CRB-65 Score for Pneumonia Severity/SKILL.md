---
name: CRB-65 Score for Pneumonia Severity
description: Stratifies severity and risk of mortality in community-acquired pneumonia to guide disposition (outpatient vs. inpatient vs. ICU).
inputs:
  - name: confusion
    type: boolean
    description: Whether the patient has new-onset confusion (disorientation, impaired consciousness, GCS <15)
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg
  - name: diastolic_bp
    type: integer
    description: Diastolic blood pressure in mmHg
  - name: age
    type: integer
    description: Patient age in years
outputs:
  - name: crb65_score
    type: integer
    description: Total CRB-65 score (0-4)
  - name: risk_category
    type: string
    description: Risk stratification category (low, intermediate, high)
  - name: disposition
    type: string
    description: Recommended disposition based on score
---

# CRB-65 Score for Pneumonia Severity

## Description
The CRB-65 score is a validated clinical prediction rule for community-acquired pneumonia (CAP) that helps stratify patients by severity and risk of mortality. It is a simplified version of the CURB-65 score that does not require laboratory data (BUN), making it useful for rapid bedside assessment and outpatient settings.

## Clinical Use Case
Used for patients presenting with community-acquired pneumonia to:
- Assess disease severity
- Guide disposition decisions (outpatient vs. inpatient vs. ICU)
- Estimate mortality risk

## Calculation Steps
Assign 1 point for each of the following criteria met:

| Criterion | Definition | Points |
|-----------|-----------|--------|
| **C** - Confusion | New-onset confusion, disorientation, or altered mental status (GCS <15) | 1 |
| **R** - Respiratory rate ≥30 | Respiratory rate ≥ 30 breaths/min | 1 |
| **B** - Blood pressure | Systolic BP < 90 mmHg OR Diastolic BP ≤ 60 mmHg | 1 |
| **65** - Age ≥65 | Patient age ≥ 65 years | 1 |

**Total Score** = Sum of all criteria (range: 0–4)

## Interpretation

| Score | Risk Category | 30-Day Mortality | Disposition Recommendation |
|-------|--------------|------------------|--------------------------|
| 0 | Low | <1% | Consider outpatient management |
| 1-2 | Intermediate | 1-8% | Consider hospital admission; short-stay inpatient or supervised outpatient if score = 1 |
| 3-4 | High | 10-20%+ | Hospital admission required; consider ICU care |

## References
- Lim WS, et al. Defining community acquired pneumonia severity on presentation to hospital: an international derivation and validation study. Thorax. 2003;58(5):377-382.
- BTS Guidelines for the management of community acquired pneumonia in adults. Thorax. 2001;56 Suppl 4:IV1-64.

## How to Run
bash
python "CRB-65 Score for Pneumonia Severity/scripts/main.py" --patient_id <PATIENT_ID>
