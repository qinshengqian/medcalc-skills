---
name: Cockcroft-Gault Creatinine Clearance
description: Estimates creatinine clearance using the Cockcroft-Gault equation, which is widely used for renal dosing adjustments of medications.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: gender
    type: string
    description: Patient gender (Male or Female)
  - name: weight_kg
    type: float
    description: Patient body weight in kilograms (actual body weight)
  - name: creatinine_mg_dL
    type: float
    description: Serum creatinine in mg/dL (can be overridden via --creatinine argument for baseline values)
outputs:
  - name: crcl
    type: float
    description: Estimated creatinine clearance in mL/min
---

# Cockcroft-Gault Creatinine Clearance

## Description
The Cockcroft-Gault equation estimates creatinine clearance (CrCl) based on a patient's age, body weight, gender, and serum creatinine. It is one of the most widely used bedside estimates of renal function and remains the standard referenced by many pharmaceutical manufacturers for drug dosing adjustments.

## Clinical Use Case
- Renal dosing adjustments for antimicrobials (e.g., TMP-SMX, amphotericin B, aminoglycosides)
- Assessing renal function before prescribing nephrotoxic medications
- Part of overall risk assessment and prognosis in critically ill patients
- Used in combination with other risk scores for comprehensive clinical assessment

## Calculation Steps
1. Obtain patient's age (years), actual body weight (kg), gender, and serum creatinine (mg/dL)
2. Apply the Cockcroft-Gault formula:
   - CrCl (mL/min) = [(140 - Age) × Weight (kg)] / [72 × Serum Creatinine (mg/dL)]
   - If female, multiply the result by 0.85
3. Round to one decimal place

## Interpretation
- CrCl ≥ 90 mL/min: Normal renal function (Stage 0)
- CrCl 60-89 mL/min: Mildly decreased (Stage 2 CKD if persistent)
- CrCl 30-59 mL/min: Moderately decreased (Stage 3 CKD)
- CrCl 15-29 mL/min: Severely decreased (Stage 4 CKD)
- CrCl < 15 mL/min: Kidney failure (Stage 5 CKD)

Note: For drug dosing, specific cutoffs vary by medication. Always consult pharmaceutical prescribing information.

### Obesity Consideration
For obese patients (actual body weight > 130% of IBW), using actual body weight in the Cockcroft-Gault equation overestimates CrCl because adipose tissue is less metabolically active than lean body mass. Use **Adjusted Body Weight (AdjBW)** instead:
- AdjBW = IBW + 0.4 × (Actual BW - IBW)
- IBW (Devine): Males = 50 + 2.3 × (height in inches - 60); Females = 45.5 + 2.3 × (height in inches - 60)
- Pass AdjBW via the `--weight` argument when using this script for obese patients.

## How to Run
bash
python "Cockcroft-Gault Creatinine Clearance/scripts/main.py" --patient_id <PATIENT_ID>


If birth_date is not available in the EHR, provide age explicitly:
bash
python "Cockcroft-Gault Creatinine Clearance/scripts/main.py" --patient_id <PATIENT_ID> --age 36


If weight is not available in the EHR, provide weight explicitly:
bash
python "Cockcroft-Gault Creatinine Clearance/scripts/main.py" --patient_id <PATIENT_ID> --weight 75.0


To use a baseline or specific creatinine value (e.g., for drug dosing in AKI or carboplatin Calvert formula):
bash
python "Cockcroft-Gault Creatinine Clearance/scripts/main.py" --patient_id <PATIENT_ID> --creatinine 1.7


All arguments can be combined:
bash
python "Cockcroft-Gault Creatinine Clearance/scripts/main.py" --patient_id <PATIENT_ID> --age 62 --weight 78.0 --creatinine 1.7


## References
- Cockcroft DW, Gault MH. Prediction of creatinine clearance from serum creatinine. Nephron. 1976;16(1):31-41.