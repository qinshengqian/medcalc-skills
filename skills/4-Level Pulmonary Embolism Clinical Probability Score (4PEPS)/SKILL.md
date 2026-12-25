---
name: 4-Level Pulmonary Embolism Clinical Probability Score (4PEPS)
description: Stratifies patients into 4 probability levels for pulmonary embolism to guide diagnostic workup
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: 4PEPS_score
    type: integer
    description: Total 4PEPS score (0-10)
  - name: probability_level
    type: string
    description: Probability level (Very Low, Low, Moderate, High)
  - name: recommendation
    type: string
    description: Recommended clinical action based on probability level
---

# 4-Level Pulmonary Embolism Clinical Probability Score (4PEPS)

## Description
The 4PEPS is a clinical prediction rule that stratifies patients with suspected pulmonary embolism into four probability levels. It uses 10 binary clinical variables, each contributing 1 point, to guide the diagnostic workup pathway.

## Clinical Use Case
Used in the emergency department or clinical setting when a patient presents with signs or symptoms suggestive of pulmonary embolism. Helps determine whether PE can be safely excluded, whether D-dimer testing is appropriate, or whether direct CTPA imaging should be pursued.

## Calculation Steps
The 4PEPS assigns 1 point for each of the following 10 criteria present:

1. **Age ≥65 years** (1 point)
2. **Heart rate ≥100 bpm** (1 point)
3. **Prior VTE** (history of DVT or PE) (1 point)
4. **Active cancer** (treatment within 6 months or palliative) (1 point)
5. **Surgery or immobilization within past 30 days** (≥3 days bedrest) (1 point)
6. **Hemoptysis** (1 point)
7. **Unilateral leg swelling with tenderness** (1 point)
8. **Pleuritic chest pain** (1 point)
9. **Exogenous estrogen or progesterone use** (1 point)
10. **Recent trauma within 30 days** (1 point)

**Total Score** = Sum of all points (range 0-10)

## Interpretation

| Score | Probability Level | PE Prevalence | Recommended Action |
|-------|-------------------|---------------|-------------------|
| 0 | Very Low | ~1% | PE can be safely excluded without D-dimer testing |
| 1-2 | Low | ~5-10% | D-dimer testing appropriate; if negative, PE unlikely |
| 3-4 | Moderate | ~15-25% | CTPA recommended; D-dimer alone may be insufficient |
| ≥5 | High | ~40-50% | CTPA strongly recommended; consider anticoagulation pending imaging |

## How to Run
bash
python "4-Level Pulmonary Embolism Clinical Probability Score (4PEPS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Kline JA, et al. Multicenter, Randomized Trial of the 4-Level Pulmonary Embolism Clinical Probability Score. 2021.
- Kline JA, et al. Derivation and validation of a multivariate model to predict mortality from pulmonary embolism with or without thrombolytic therapy. 2022.