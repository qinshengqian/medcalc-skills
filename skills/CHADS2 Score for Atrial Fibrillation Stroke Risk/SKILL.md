---
name: CHADS2 Score for Atrial Fibrillation Stroke Risk
description: Calculates the CHADS2 score to estimate stroke risk in patients with non-valvular atrial fibrillation.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: chads2_score
    type: integer
    description: Total CHADS2 score (0-6)
  - name: risk_category
    type: string
    description: Risk category based on score (Low/Moderate/High)
  - name: stroke_risk
    type: string
    description: Annual stroke risk percentage based on score
---

# CHADS2 Score for Atrial Fibrillation Stroke Risk

## Description
The CHADS2 score is a validated clinical prediction rule for estimating the risk of stroke in patients with non-valvular atrial fibrillation (AF). It is a simpler predecessor to the CHA2DS2-VASc score and helps guide anticoagulation decisions.

## Clinical Use Case
Used to assess stroke risk in patients with non-valvular atrial fibrillation to determine the need for anticoagulation therapy. It is particularly useful as a cross-check against the CHA2DS2-VASc score to confirm risk categorization.

## Calculation Steps
The CHADS2 score assigns points as follows:

| Component | Criteria | Points |
|-----------|----------|--------|
| **C** | Congestive Heart Failure (or LV dysfunction) | 1 |
| **H** | Hypertension (history of, or current treatment) | 1 |
| **A** | Age ≥ 75 years | 1 |
| **D** | Diabetes Mellitus | 1 |
| **S₂** | Prior Stroke, TIA, or Thromboembolism | 2 |

**Total Score Range: 0-6**

## Interpretation

| Score | Risk Category | Annual Stroke Risk | Recommendation |
|-------|--------------|-------------------|----------------|
| 0 | Low | ~1.9% | No anticoagulation or aspirin |
| 1 | Moderate | ~2.8% | Consider anticoagulation or aspirin |
| 2+ | High | ~4.0-18.2% | Anticoagulation recommended |

## How to Run
bash
python "CHADS2 Score for Atrial Fibrillation Stroke Risk/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Gage BF, et al. Validation of clinical classification schemes for predicting stroke: results from the National Registry of Atrial Fibrillation. JAMA. 2001;285(22):2864-2870.
- Gage BF, et al. Selecting patients with atrial fibrillation for anticoagulation: stroke risk stratification in patients taking aspirin. Circulation. 2004;110(16):2287-2292.