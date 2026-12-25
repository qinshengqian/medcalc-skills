---
name: CHA₂DS₂-VA Score for Atrial Fibrillation Stroke Risk
description: Calculates the CHA2DS2-VA score (sex-neutral version of CHA2DS2-VASc) to estimate stroke risk in patients with non-valvular atrial fibrillation.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: cha2ds2_va_score
    type: integer
    description: Total CHA2DS2-VA score (0-8)
  - name: risk_category
    type: string
    description: Risk category based on score (Low/Moderate/High)
  - name: stroke_risk
    type: string
    description: Annual stroke risk percentage based on score
---

# CHA₂DS₂-VA Score for Atrial Fibrillation Stroke Risk

## Description
The CHA₂DS₂-VA score is a sex-neutral adaptation of the CHA₂DS₂-VASc score for estimating stroke risk in patients with non-valvular atrial fibrillation (AF). It removes the Sex Category (Sc) component, providing a risk assessment that does not differentially weight sex. This is particularly useful for reassessing male patients where the CHA₂DS₂-VASc may underrepresent risk by giving a 0 for male sex, or for a sex-neutral approach to risk stratification.

## Clinical Use Case
Used as a sex-neutral alternative to CHA₂DS₂-VASc for stroke risk assessment in non-valvular AF. Helpful when clinicians want to evaluate embolic risk without the sex-based adjustment, particularly in borderline cases where the sex weighting may affect the treatment threshold decision.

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
| **A** | Age 65-74 years | 1 |

**Total Score Range: 0-8** (Age categories are mutually exclusive)

Note: This is identical to CHA₂DS₂-VASc minus the Sex Category (Sc) component.

## Interpretation

| Score | Risk Category | Annual Stroke Risk | Recommendation |
|-------|--------------|-------------------|----------------|
| 0 | Low | 0% | No anticoagulation |
| 1 | Low-Moderate | ~1.3% | Consider anticoagulation; individualize decision |
| 2 | Moderate | ~2.2% | Anticoagulation generally recommended |
| ≥3 | High | ≥3.2% | Anticoagulation recommended |

## How to Run
bash
python "CHA2DS2-VA Score for Atrial Fibrillation Stroke Risk/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Van den Ham HA, et al. Quantifying the stroke risk in non-valvular atrial fibrillation: a lost cause? Eur Heart J. 2021;42(38):3933-3940.
- Lip GYH, et al. Refining clinical risk stratification for predicting stroke and thromboembolism in atrial fibrillation using a novel risk factor-based approach: the euro heart survey on atrial fibrillation. Chest. 2010;137(2):263-272.
