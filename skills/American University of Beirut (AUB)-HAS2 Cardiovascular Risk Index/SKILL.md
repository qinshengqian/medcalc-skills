---
name: American University of Beirut (AUB)-HAS2 Cardiovascular Risk Index
description: Stratifies cardiovascular risk of patients undergoing noncardiac surgery based on 6 clinical variables.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: hemoglobin
    type: float
    description: Hemoglobin level in g/dL
  - name: history_of_heart_disease
    type: boolean
    description: History of previous MI, coronary angioplasty, cardiac surgery, heart failure, atrial fibrillation, or moderate/severe valvular disease
  - name: angina_or_dyspnea
    type: boolean
    description: Presence of angina or dyspnea symptoms
  - name: vascular_surgery
    type: boolean
    description: Whether the planned surgery is vascular surgery
  - name: surgical_urgency
    type: string
    description: Surgical urgency - 'Elective' or 'Emergency'
outputs:
  - name: aub_has2_score
    type: integer
    description: Total AUB-HAS2 score (0-6)
  - name: risk_category
    type: string
    description: Risk category (Low/Intermediate/High)
  - name: estimated_risk
    type: string
    description: Estimated 30-day cardiovascular event risk
---

# American University of Beirut (AUB)-HAS2 Cardiovascular Risk Index

## Description
The AUB-HAS2 Cardiovascular Risk Index is a validated tool that stratifies cardiovascular risk for patients undergoing noncardiac surgery. It uses 6 readily available clinical variables to predict 30-day postoperative cardiovascular events including myocardial infarction, heart failure, serious arrhythmias, and cardiac arrest.

## Clinical Use Case
This index is used during preoperative assessment of patients scheduled for noncardiac surgery to determine the likelihood of perioperative cardiovascular complications. It helps guide decisions about the need for additional cardiac testing, enhanced perioperative monitoring, and cardiology consultation.

## Calculation Steps
The AUB-HAS2 score is calculated by summing points across 6 variables:

1. **Age ≥75 years**: +1 point (0 if <75)
2. **Hemoglobin <12 g/dL**: +1 point (0 if ≥12)
3. **History of heart disease**: +1 point (0 if none)
   - Includes: previous MI, coronary angioplasty, cardiac surgery, heart failure, atrial fibrillation, or moderate/severe valvular disease confirmed by echocardiography
4. **Angina or dyspnea**: +1 point (0 if neither)
5. **Vascular surgery**: +1 point (0 if non-vascular)
6. **Emergency surgery**: +1 point (0 if elective)

**Total score ranges from 0 to 6.**

## Interpretation

| Score | Risk Category | 30-Day CV Event Risk |
|-------|--------------|---------------------|
| 0 | Low | ~0.3% |
| 1-2 | Intermediate | 3-10% |
| ≥3 | High | >10% |

### Management Recommendations
- **Low risk (score 0-1)**: No further cardiovascular testing required; ensure optimal therapy for underlying cardiovascular disease.
- **Intermediate (score 2-3) and High risk (score >3)**: Consider baseline ECG and optimize cardiovascular disease treatment; additional evaluation (BNP, troponin, stress testing, echocardiography, cardiology consultation) may be appropriate if the patient has symptoms and/or if results could alter management.

## How to Run
bash
python "American University of Beirut (AUB)-HAS2 Cardiovascular Risk Index/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Dakik HA, et al. AUB-HAS2 Cardiovascular Risk Index: Performance in Validation Studies. J Am Heart Assoc. 2020;9(9):e016228.
- Msheik A, et al. Performance of the AUB-HAS2 Cardiovascular Risk Index in External Validation Studies. Vasc Med. 2021;26(5):499-507.
- 2024 ACC/AHA Perioperative Cardiovascular Management Guidelines.