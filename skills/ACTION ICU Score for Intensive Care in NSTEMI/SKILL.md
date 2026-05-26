---
name: ACTION ICU Score for Intensive Care in NSTEMI
description: Predicts risk of NSTEMI complications requiring ICU care in initially stable patients with NSTEMI.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database.
outputs:
  - name: action_icu_score
    type: integer
    description: Total ACTION ICU Score (0-19 range).
  - name: risk_of_complications
    type: string
    description: Qualitative risk level (low, intermediate, high) for ICU-requiring complications.
---

# ACTION ICU Score for Intensive Care in NSTEMI

## Description
The ACTION ICU Score quantifies the risk of initially stable patients with NSTEMI developing a complication requiring ICU care (cardiac arrest, shock, high-grade AV block, respiratory failure, stroke, or death during index admission). It was derived from the ACTION Registry and is designed to guide triage decisions regarding ICU versus non-ICU admission.

## Clinical Use Case
Use this score for emergency department patients diagnosed with NSTEMI who are initially uncomplicated (no active hemodynamic instability at presentation) to determine whether ICU-level monitoring is warranted or whether step-down/telemetry care may be appropriate.

## Calculation Steps
The score is computed by summing points across 9 clinical variables:

| Variable | Criteria | Points |
|---|---|---|
| Age | <70 years | 0 |
| | ≥70 years | +1 |
| Serum creatinine (mg/dL) | <1.1 | 0 |
| | ≥1.1 | +1 |
| Heart rate (bpm) | <85 | 0 |
| | 85–100 | +1 |
| | ≥100 | +3 |
| Systolic blood pressure (mmHg) | ≥145 | 0 |
| | 125–145 | +1 |
| | <125 | +3 |
| Troponin ratio (initial troponin / ULN) | <12 | 0 |
| | ≥12 | +2 |
| Signs/symptoms of heart failure | No | 0 |
| | Yes | +5 |
| ST segment depression on ECG | No | 0 |
| | Yes | +1 |
| Prior revascularization | Yes | 0 |
| | No | +1 |
| Chronic lung disease | No | 0 |
| | Yes | +2 |

## Interpretation
- **Score 0–4**: Low risk — may be considered for admission outside of an ICU setting (complication rate generally <5%).
- **Score 5–8**: Intermediate risk — ICU admission should be strongly considered; individualize based on institutional resources.
- **Score ≥9**: High risk — early admission to the ICU recommended; significant probability of complications requiring intensive care.
- Hospital systems should define their own threshold for ICU admission based on ICU capacity and non-ICU resource availability.

## Important Notes
- This calculator has not been externally validated extensively and should be used with caution.
- This predictive tool should not replace clinical judgment.
- Not all factors benefiting from ICU care can be accounted for in this score.

## References
- Fanaroff AC et al. Risk Score to Predict Need for Intensive Care in Initially Stable Patients With NSTEMI. J Am Coll Cardiol. 2018;71(11):Supplement A. PMID: 29802146.
- MDCalc: ACTION ICU Score for Intensive Care in NSTEMI. https://www.mdcalc.com/calc/10020/action-icu-score-intensive-care-nstemi

## How to Run
bash
python "ACTION ICU Score for Intensive Care in NSTEMI/scripts/main.py" --patient_id <PATIENT_ID>
