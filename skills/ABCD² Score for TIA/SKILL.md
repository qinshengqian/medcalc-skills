---
name: ABCD² Score for TIA
description: Calculates the ABCD² score to predict the short-term risk of stroke following a transient ischemic attack (TIA).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Total ABCD² score (0-7)
  - name: risk_category
    type: string
    description: Risk category (Low, Moderate, or High) based on the score
---

# ABCD² Score for TIA

## Description
The ABCD² score is a clinical prediction tool used to estimate the short-term risk of stroke following a transient ischemic attack (TIA). It was developed to help clinicians identify patients who are at highest risk of stroke in the 2, 7, and 90 days following a TIA, and thus may benefit from urgent evaluation and hospital admission.

## Clinical Use Case
Use this calculator when a patient presents with symptoms consistent with a TIA (transient neurological deficit lasting < 24 hours) to determine their near-term stroke risk and guide disposition decisions (admission vs. outpatient workup).

## Calculation Steps
The ABCD² score is calculated from five components:

| Component | Criteria | Points |
|-----------|----------|--------|
| **A** - Age | Age ≥ 60 years | 1 |
| **B** - Blood pressure | Systolic ≥ 140 mmHg OR Diastolic ≥ 90 mmHg | 1 |
| **C** - Clinical features | Unilateral weakness | 2 |
| | Speech disturbance without weakness | 1 |
| | Other | 0 |
| **D** - Duration | ≥ 60 minutes | 2 |
| | 10-59 minutes | 1 |
| | < 10 minutes | 0 |
| **D** - Diabetes | History of diabetes (diagnosis or on diabetic medication) | 1 |

**Maximum score = 7**

## Interpretation

| Score | Risk Category | 2-Day Stroke Risk | 7-Day Stroke Risk | 90-Day Stroke Risk |
|-------|--------------|-------------------|-------------------|--------------------|
| 0-3 | Low | ~1.0% | ~1.2% | ~3.1% |
| 4-5 | Moderate | ~4.1% | ~5.9% | ~9.8% |
| 6-7 | High | ~8.1% | ~11.7% | ~17.8% |

- **Low risk (0-3)**: May be considered for urgent outpatient workup with initiation of secondary prevention.
- **Moderate risk (4-5)**: Hospital admission recommended for expedited workup (carotid imaging, cardiac monitoring, secondary prevention).
- **High risk (6-7)**: Strong indication for hospital admission and urgent comprehensive evaluation.

## References
1. Johnston SC, Gress DR, Browner WS, Sidney S. Short-term prognosis after emergency department diagnosis of TIA. JAMA. 2000;284(22):2901-2906.
2. Johnston SC, Rothwell PM, Nguyen-Huynh MN, et al. Validation and refinement of scores to predict very early stroke risk after transient ischaemic attack. Lancet. 2007;369(9558):283-292.
3. MDCalc: ABCD² Score for TIA. https://www.mdcalc.com/abcd2-score-tia

## How to Run

python scripts/main.py --patient_id <PATIENT_ID>
