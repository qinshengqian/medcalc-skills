---
name: Gupta Perioperative Risk for Myocardial Infarction or Cardiac Arrest (MICA)
description: Predicts risk of MI or cardiac arrest within 30 days after noncardiac surgery based on age, functional status, ASA class, creatinine, and procedure type.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: functional_status
    type: string
    description: Functional status - Independent, Partially dependent, or Totally dependent
  - name: asa_class
    type: integer
    description: ASA physical status class (1-5)
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL
  - name: procedure_risk
    type: string
    description: Procedure risk category - Intermediate or High (aortic, major vascular, intraperitoneal, intrathoracic)
outputs:
  - name: mica_risk_points
    type: integer
    description: Calculated risk point total
  - name: mica_risk_percentage
    type: float
    description: Estimated 30-day risk of MI or cardiac arrest as a percentage
---

# Gupta Perioperative Risk for Myocardial Infarction or Cardiac Arrest (MICA)

## Description
The Gupta Perioperative Risk for MICA score predicts the risk of myocardial infarction or cardiac arrest (MICA) within 30 days after noncardiac surgery. It was developed from the NSQIP database and uses five readily available preoperative variables to stratify patients into risk categories.

## Clinical Use Case
This calculator is used in the preoperative setting to assess a patient's risk of perioperative cardiac events (MI or cardiac arrest). It helps determine whether additional cardiac evaluation (e.g., cardiology consultation, stress testing, echocardiogram) or enhanced perioperative monitoring (e.g., postoperative telemetry) is warranted before proceeding with surgery.

## Calculation Steps
1. **Determine age category**: Age ≥75 years assigns risk points.
2. **Assess functional status**: Partially or totally dependent functional status assigns risk points. Independent status does not.
3. **Identify ASA class**: ASA class ≥III assigns risk points.
4. **Evaluate creatinine**: Serum creatinine >1.5 mg/dL (or preoperative dialysis) assigns risk points.
5. **Classify procedure risk**: High-risk procedures (aortic, major vascular, intraperitoneal, intrathoracic) assign risk points. Intermediate-risk procedures do not.
6. **Sum risk points** and map to estimated 30-day MICA probability.

### Risk Point Mapping (Approximate)
| Points | Estimated 30-Day MICA Risk |
|--------|--------------------------|
| 0      | ~0.1%                    |
| 1      | ~0.3%                    |
| 2      | ~0.8%                    |
| 3      | ~1.6%                    |
| 4      | ~3.0%                    |
| 5      | ~5.0%                    |

## Interpretation
- **Low risk (0-1 points, <0.5%)**: Standard perioperative monitoring is generally sufficient; no additional cardiac testing required per ACC/AHA guidelines.
- **Intermediate risk (2 points, ~0.8%)**: Consider clinical context; may proceed with standard monitoring. Enhanced monitoring may be considered based on individual patient factors.
- **High risk (≥3 points, >1.5%)**: Consider additional cardiovascular evaluation including cardiology consultation, stress testing, and/or echocardiogram. Enhanced intraoperative hemodynamic monitoring and postoperative telemetry are recommended.

## References
- Gupta PK, Gupta H, Sundaram A, et al. Development and validation of a risk calculator for prediction of cardiac risk after surgery. Circulation. 2011;124(4):381-387.
- ACC/AHA 2014 Guidelines on Perioperative Cardiovascular Evaluation and Management of Patients Undergoing Noncardiac Surgery.

## How to Run
To calculate the Gupta MICA risk for a specific patient, run:

bash
python "Gupta Perioperative Risk for Myocardial Infarction or Cardiac Arrest (MICA)/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's age, functional status, ASA class, creatinine, and procedure type.
2. Calculate the MICA risk points and estimated probability.
3. Output the results to stdout.