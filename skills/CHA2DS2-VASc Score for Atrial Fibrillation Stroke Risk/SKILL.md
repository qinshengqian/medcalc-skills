---
name: CHA2DS2-VASc Score for Atrial Fibrillation Stroke Risk
description: Calculates the CHA2DS2-VASc score to estimate stroke risk in patients with non-valvular atrial fibrillation and guides anticoagulation decisions.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: cha2ds2_vasc_score
    type: integer
    description: Total CHA2DS2-VASc score (0-9)
  - name: risk_category
    type: string
    description: Risk category based on score (Low/Moderate/High)
  - name: annual_stroke_risk
    type: string
    description: Annual stroke risk percentage based on score
  - name: anticoagulation_recommendation
    type: string
    description: Anticoagulation recommendation based on score
---

# CHA2DS2-VASc Score for Atrial Fibrillation Stroke Risk

## Description
The CHA2DS2-VASc score is a validated clinical prediction rule for estimating the risk of stroke in patients with non-valvular atrial fibrillation (AF). It is an extension of the CHADS2 score that incorporates additional risk factors including age stratification (65-74 vs ≥75), vascular disease, and sex category. It is the preferred risk stratification tool per ACC/AHA/HRS and ESC guidelines.

## Clinical Use Case
Used to assess stroke risk in patients with non-valvular atrial fibrillation to determine the need for anticoagulation therapy. It is the recommended first-line tool for stroke risk stratification in AF patients, superseding the original CHADS2 score due to better identification of truly low-risk patients.

## Calculation Steps
The CHA2DS2-VASc score assigns points as follows:

| Component | Criteria | Points |
|-----------|----------|--------|
| **C** | Congestive Heart Failure / LV dysfunction | 1 |
| **H** | Hypertension (history of, or current treatment) | 1 |
| **A₂** | Age ≥ 75 years | 2 |
| **D** | Diabetes Mellitus | 1 |
| **S₂** | Prior Stroke, TIA, or Thromboembolism | 2 |
| **V** | Vascular Disease (prior MI, PAD, or aortic plaque) | 1 |
| **A** | Age 65-74 years | 1 |
| **Sc** | Sex Category (Female) | 1 |

**Total Score Range: 0-9**

Note: Age is mutually exclusive - a patient ≥75 gets 2 points only (not an additional 1 for age 65-74).

## Interpretation

| Score | Risk Category | Annual Stroke Risk | Recommendation |
|-------|--------------|-------------------|----------------|
| 0 (male) | Low | 0% | No anticoagulation recommended |
| 0 (female) | Low | 0% | No anticoagulation recommended (sex point alone does not warrant anticoagulation) |
| 1 (male) | Low-Moderate | ~1.3% | Consider anticoagulation; OAC may be considered based on patient preferences |
| 1 (female) | Low | 0% | No anticoagulation recommended (sex point alone) |
| 2+ | Moderate-High | ~2.2%-15.2% | Anticoagulation recommended (NOAC preferred over warfarin) |

### Male patients:
- Score 0: No anticoagulation
- Score 1: Consider OAC or no therapy (shared decision-making)
- Score ≥2: OAC recommended

### Female patients:
- Score 0 or 1 (sex point only): No anticoagulation
- Score 2: Consider OAC (shared decision-making)
- Score ≥3: OAC recommended

## How to Run
bash
python "CHA2DS2-VASc Score for Atrial Fibrillation Stroke Risk/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Lip GY, et al. Refining clinical risk stratification for predicting stroke and thromboembolism in atrial fibrillation using a novel risk factor-based approach: the euro heart survey on atrial fibrillation. Chest. 2010;137(2):263-272.
- January CT, et al. 2019 AHA/ACC/HRS Focused Update of the 2014 AHA/ACC/HRS Guideline for the Management of Patients With Atrial Fibrillation. Circulation. 2019;140(2):e125-e151.
- Hindricks G, et al. 2020 ESC Guidelines for the diagnosis and management of atrial fibrillation. Eur Heart J. 2021;42(5):373-498.