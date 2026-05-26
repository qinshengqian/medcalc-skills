---
name: Woo Perioperative Risk
description: Estimates 30-day risk of stroke, major cardiac complications (MI or cardiac arrest), and mortality after non-cardiac surgery
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: history_of_stroke
    type: boolean
    description: History of stroke or TIA
  - name: history_of_cad
    type: boolean
    description: History of coronary artery disease
  - name: asa_class
    type: integer
    description: ASA physical status class (1-5)
  - name: hematocrit_le_27
    type: boolean
    description: Serum hematocrit ≤ 27%
  - name: serum_sodium
    type: float
    description: Serum sodium in mEq/L
  - name: creatinine_gt_1_8
    type: boolean
    description: Serum creatinine > 1.8 mg/dL
  - name: emergency_surgery
    type: boolean
    description: Whether surgery is emergency
  - name: surgery_type
    type: string
    description: Surgery risk category (intermediate or high)
outputs:
  - name: stroke_risk
    type: float
    description: Estimated 30-day perioperative stroke risk (%)
  - name: cardiac_risk
    type: float
    description: Estimated 30-day perioperative cardiac risk (MI or cardiac arrest) (%)
  - name: mortality_risk
    type: float
    description: Estimated 30-day all-cause mortality risk (%)
---

# Woo Perioperative Risk

## Description
The Woo Perioperative Risk model estimates 30-day risk of stroke, major cardiac complications (myocardial infarction or cardiac arrest), and all-cause mortality after non-cardiac surgery. It was developed and validated in over 1.16 million patients from the ACS-NSQIP database.

This calculator is particularly useful when a clinician wants to assess postoperative stroke risk in addition to cardiac risk — a major surgical complication not captured by RCRI or Gupta MICA.

## Clinical Use Case
- Preoperative risk assessment for patients undergoing non-cardiac surgery
- When stroke risk estimation is needed alongside cardiac and mortality risk
- Helpful for informed consent discussions and level-of-care planning
- Guides decisions about perioperative monitoring intensity and neurologic surveillance

## Calculation Steps
1. **Retrieve patient data** from EHR: age, comorbidities (stroke/TIA, CAD), ASA class, lab values (hematocrit, sodium, creatinine), surgical context (emergency status, surgery type)
2. **Assign risk points** based on each variable:
   - Age: 1 point per 5 years above 40
   - History of stroke/TIA: +2 points
   - History of CAD: +1.5 points
   - ASA Class III: +1.5 points; ASA Class IV+: +3 points
   - Hematocrit ≤ 27%: +2 points
   - Serum sodium outside 136-145 mEq/L: +1 point
   - Serum creatinine > 1.8 mg/dL: +1 point
   - Emergency surgery: +3 points
   - Intermediate-risk surgery: +1 point; High-risk surgery: +2 points
3. **Calculate total points** and map to risk estimates for stroke, cardiac events, and mortality using weighted conversion
4. **Interpret results** in clinical context alongside other risk scores

## Interpretation
- **Stroke risk**: Higher risk warrants enhanced postoperative neurologic surveillance and consideration of perioperative anticoagulation/antiplatelet management
- **Cardiac risk**: Elevated risk may indicate need for telemetry monitoring, perioperative beta-blockade, or cardiology consultation
- **Mortality risk**: High mortality estimates should prompt goals-of-care discussions and consideration of preoperative optimization

## Data Sources (EHR Tables)
- `patient_information` / `visit_inpatient`: Age
- `diagnostic_record`: Stroke/TIA history, CAD diagnosis
- `anethesia_record`: ASA class
- `laboratory_result`: Hematocrit, sodium, creatinine
- `admission_record`: Emergency status, surgery type

## How to Run
bash
python "Woo Perioperative Risk/scripts/main.py" --patient_id <PATIENT_ID>


## References
Woo SH, et al. Development and Validation of a Prediction Model for Stroke, Cardiac, and Mortality Risk After Non‐Cardiac Surgery. Journal of the American Heart Association, February 2021.