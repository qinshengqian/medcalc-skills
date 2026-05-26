---
name: Revised Cardiac Risk Index for Pre-Operative Risk
description: Estimates the risk of perioperative cardiac complications (MI, cardiac arrest, ventricular fibrillation, pulmonary edema, complete heart block) for patients undergoing noncardiac surgery
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: rcri_score
    type: integer
    description: Total RCRI score (0-6)
  - name: risk_class
    type: string
    description: Risk category based on score
  - name: complication_rate
    type: float
    description: Estimated rate of major cardiac complications
---

# Revised Cardiac Risk Index for Pre-Operative Risk

## Description
The Revised Cardiac Risk Index (RCRI), also known as the Lee Index, is a validated tool for estimating the risk of major perioperative cardiac complications in patients undergoing noncardiac surgery. It was developed by Lee et al. in 1999 and remains one of the most widely used preoperative cardiac risk assessment tools.

## Clinical Use Case
Used during preoperative evaluation to assess baseline cardiac risk for patients scheduled for noncardiac surgery. Helps determine whether additional cardiac testing or optimization is warranted before proceeding with surgery.

## Calculation Steps
The RCRI assigns 1 point for each of the following 6 criteria:

1. **High-risk surgery** (intraperitoneal, intrathoracic, or suprainguinal vascular procedures) - 1 point
2. **Ischemic heart disease** (history of MI, positive exercise test, current complaint of chest pain, use of nitrate therapy, or ECG with pathological Q waves) - 1 point
3. **Heart failure** (history of HF, pulmonary edema, paroxysmal nocturnal dyspnea, bilateral rales, S3 gallop, or chest X-ray showing pulmonary vascular redistribution) - 1 point
4. **Cerebrovascular disease** (history of TIA or stroke) - 1 point
5. **Insulin therapy for diabetes** - 1 point
6. **Preoperative creatinine ≥ 2.0 mg/dL** (or ≥ 177 µmol/L) - 1 point

Total score ranges from 0 to 6.

## Interpretation
| RCRI Score | Risk Class | Estimated Rate of Major Cardiac Complications |
|------------|-----------|----------------------------------------------|
| 0 | Very Low | 0.4% |
| 1 | Low | 0.9% |
| 2 | Moderate | 6.6% |
| ≥ 3 | High | ≥ 11.0% |

- **Score 0-1**: Low risk - generally proceed with surgery without additional cardiac testing
- **Score 2**: Intermediate risk - consider functional capacity; if adequate (DASI ≥ 34 or METs ≥ 4), proceed with surgery; if poor, consider additional testing
- **Score ≥ 3**: High risk - further cardiac evaluation may be warranted, especially if functional capacity is poor

## How to Run
bash
python "Revised Cardiac Risk Index for Pre-Operative Risk/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Lee TH, Marcantonio ER, Mangione CM, et al. Derivation and prospective validation of a simple index for prediction of cardiac risk of major noncardiac surgery. Circulation. 1999;100(10):1043-1049.
- Devereaux PJ, Goldman L, Cook DJ, et al. Perioperative cardiac events in patients undergoing noncardiac surgery: a review of the magnitude of the problem, the pathophysiology of the events and methods to estimate and communicate risk. CMAJ. 2005;173(6):627-634.