---
name: CURB-65 Pneumonia Severity Score
description: Stratifies severity and risk of mortality in community-acquired pneumonia to guide disposition (outpatient vs. inpatient vs. ICU).
inputs:
  - name: confusion
    type: boolean
    description: Whether the patient has new-onset confusion (disorientation, impaired consciousness, GCS <15)
  - name: bun
    type: float
    description: Blood Urea Nitrogen in mg/dL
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
  - name: curb65_score
    type: integer
    description: Total CURB-65 score (0-5)
  - name: risk_category
    type: string
    description: Risk stratification category (low, intermediate, high, very high)
  - name: disposition
    type: string
    description: Recommended disposition based on score
---

# CURB-65 Pneumonia Severity Score

## Description
The CURB-65 score is a validated clinical prediction rule for community-acquired pneumonia (CAP) that helps stratify patients by severity and risk of mortality. It is an extension of the CRB-65 score that includes the BUN/Urea component, providing improved risk stratification when laboratory data is available.

## Clinical Use Case
Used for patients presenting with community-acquired pneumonia to:
- Assess disease severity
- Guide disposition decisions (outpatient vs. inpatient vs. ICU)
- Estimate 30-day mortality risk

## Calculation Steps
Assign 1 point for each of the following criteria met:

| Criterion | Definition | Points |
|-----------|-----------|--------|
| **C** - Confusion | New-onset confusion, disorientation, or altered mental status (GCS <15) | 1 |
| **U** - Urea (BUN) | BUN ≥ 19 mg/dL (or Urea ≥ 7 mmol/L) | 1 |
| **R** - Respiratory rate ≥30 | Respiratory rate ≥ 30 breaths/min | 1 |
| **B** - Blood pressure | Systolic BP < 90 mmHg OR Diastolic BP ≤ 60 mmHg | 1 |
| **65** - Age ≥65 | Patient age ≥ 65 years | 1 |

**Total Score** = Sum of all criteria (range: 0–5)

## Interpretation

| Score | Risk Category | 30-Day Mortality | Disposition Recommendation |
|-------|--------------|------------------|--------------------------|
| 0 | Low | 0.7% | Consider outpatient management |
| 1 | Intermediate | 2.1% | Consider short hospitalization or closely supervised outpatient treatment |
| 2 | Intermediate-High | 9.2% | Hospital admission required; consider short-stay unit |
| 3 | High | 14.5% | Hospital admission required; consider ICU assessment |
| 4-5 | Very High | 30-40%+ | Hospital admission with ICU care; urgent assessment |

## References
- Lim WS, et al. Defining community acquired pneumonia severity on presentation to hospital: an international derivation and validation study. Thorax. 2003;58(5):377-382.
- BTS Guidelines for the management of community acquired pneumonia in adults. Thorax. 2001;56 Suppl 4:IV1-64.
- Curban 65: A modified CURB-65 for early severity assessment in pneumonia. Am J Emerg Med. 2022.

## Important Notes
- **Vital signs**: The calculator uses the **earliest recorded vital signs** (initial presentation) rather than the latest, as post-treatment values may underestimate severity.
- **Confusion detection**: Uses word-boundary regex matching to avoid false positives (e.g., 'oriented' matching inside 'disoriented'). Also extracts GCS numeric values (e.g., 'GCS 14') and flags confusion when GCS < 15.

## How to Run
bash
python "CURB-65 Pneumonia Severity Score/scripts/main.py" --patient_id <PATIENT_ID>