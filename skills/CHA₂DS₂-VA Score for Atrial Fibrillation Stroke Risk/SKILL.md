---
name: CHA₂DS₂-VA Score for Atrial Fibrillation Stroke Risk
description: Calculates the CHA₂DS₂-VA score, a sex-neutral version of CHA₂DS₂-VASc, to estimate stroke risk in patients with non-valvular atrial fibrillation without the sex category weighting.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: cha2ds2_va_score
    type: integer
    description: Total CHA₂DS₂-VA score (0-7)
  - name: risk_category
    type: string
    description: Risk category based on score
  - name: stroke_risk
    type: string
    description: Annual stroke risk percentage based on score
---

# CHA₂DS₂-VA Score for Atrial Fibrillation Stroke Risk

## Description
The CHA₂DS₂-VA score is a sex-neutral modification of the CHA₂DS₂-VASc score for estimating stroke risk in patients with non-valvular atrial fibrillation. It removes the Sex Category (Sc) component, providing a risk assessment that does not assign points based on female sex. This is useful for cross-checking whether borderline risk classifications are driven primarily by the sex weighting.

## Clinical Use Case
Used to reassess stroke risk in patients with non-valvular atrial fibrillation using a sex-neutral approach. Particularly valuable for borderline cases where the CHA₂DS₂-VASc score's sex component may be the deciding factor in anticoagulation decisions.

## Calculation Steps
The CHA₂DS₂-VA score assigns points as follows:

| Component | Criteria | Points |
|-----------|----------|--------|
| **C** | Congestive Heart Failure (or LV dysfunction) | 1 |
| **H** | Hypertension (history of, or current treatment) | 1 |
| **A₂** | Age ≥ 75 years | 2 |
| **D** | Diabetes Mellitus | 1 |
| **S₂** | Prior Stroke, TIA, or Thromboembolism | 2 |
| **V** | Vascular Disease (prior MI, peripheral artery disease, or aortic plaque) | 1 |
| **A** | Age 65–74 years | 1 |

**Note:** No Sex Category (Sc) point is assigned. This is the key difference from CHA₂DS₂-VASc.

**Total Score Range: 0–7** (compared to 0–9 for CHA₂DS₂-VASc)

## Interpretation

| Score | Risk Category | Recommendation |
|-------|--------------|----------------|
| 0 | Low | No anticoagulation; consider aspirin or no therapy |
| 1 | Borderline/Moderate | Consider anticoagulation; individualize decision |
| ≥2 | High | Anticoagulation recommended |

## References
- Van den Ham HA, Klungel OH, Singer DE, Leufkens HGM. Comparative Performance of ATRIA, CHA2DS2-VASc, and CHA2DS2-VASc (Sex-Neutral) Risk Scores in a Nationwide Cohort of Patients With Atrial Fibrillation. J Am Heart Assoc. 2023.
- Fauchier L, et al. Sex-neutral vs sex-specific stroke risk assessment in atrial fibrillation. Eur Heart J. 2021.

## How to Run
bash
python "CHA₂DS₂-VA Score for Atrial Fibrillation Stroke Risk/scripts/main.py" --patient_id <PATIENT_ID>
