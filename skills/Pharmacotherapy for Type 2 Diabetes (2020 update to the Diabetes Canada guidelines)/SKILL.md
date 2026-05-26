---
name: Pharmacotherapy for Type 2 Diabetes (2020 update to the Diabetes Canada guidelines)
description: Recommends medications for type 2 diabetes management based on patient characteristics including age, eGFR, ASCVD, heart failure status, and CKD with albuminuria.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: eGFR
    type: float
    description: Estimated glomerular filtration rate in mL/min/1.73 m^2
  - name: has_ASCVD
    type: boolean
    description: Whether the patient has atherosclerotic cardiovascular disease
  - name: has_HF
    type: boolean
    description: Whether the patient has heart failure or ejection fraction <40%
  - name: has_CKD_albuminuria
    type: boolean
    description: Whether the patient has chronic kidney disease with albuminuria (ACR >= 30 mg/g)
  - name: A1c
    type: float
    description: Current hemoglobin A1c value in percent
  - name: on_basal_insulin
    type: boolean
    description: Whether the patient is currently on basal insulin therapy
outputs:
  - name: recommendation
    type: string
    description: Pharmacotherapy recommendation based on Diabetes Canada 2020 guidelines
---

# Pharmacotherapy for Type 2 Diabetes (2020 update to the Diabetes Canada guidelines)

## Description
This tool was developed based on the 2020 update to the Diabetes Canada Pharmacologic Glycemic Management of Type 2 Diabetes in Adults guidelines. It recommends an approach to antihyperglycemic therapy and selection of pharmaceutical agents based on patient-specific characteristics.

## Clinical Use Case
Use this calculator when a patient with type 2 diabetes requires pharmacologic glycemic management decisions, particularly when considering add-on therapy beyond current treatment. It helps clinicians select appropriate agents based on cardiovascular risk, renal function, hypoglycemia risk, and current glycemic control.

## Calculation Steps
1. **Assess metformin eligibility**: Metformin is first-line unless eGFR <30 mL/min/1.73 m². Use with caution if eGFR 30–45.
2. **Evaluate for cardioprotective agents**:
   - If ASCVD present: Add SGLT2 inhibitor or GLP-1 RA with proven cardiovascular benefit
   - If heart failure present (or EF <40%): Add SGLT2 inhibitor
   - If CKD with albuminuria (ACR ≥30 mg/g): Add SGLT2 inhibitor for renoprotection (independent of ASCVD/HF)
3. **If no ASCVD/HF/CKD-albuminuria**: Focus on efficacy, hypoglycemia risk, weight, and renal function:
   - If on basal insulin with A1c above target and eGFR ≥45: Prefer GLP-1 RA over mealtime insulin (lower hypoglycemia risk, weight benefit)
   - If eGFR 30–45: Consider DPP-4 inhibitor (renally dose-adjusted) or GLP-1 RA if eGFR permits
4. **Generate recommendation**: Combine metformin status with add-on therapy selection

## Interpretation
- **GLP-1 RA preferred** when postprandial excursions dominate, hypoglycemia risk is a concern, and weight management is important
- **SGLT2 inhibitor preferred** when heart failure or ASCVD is present, or when cardiorenal protection is prioritized
- **Mealtime insulin** considered when rapid glycemic correction is needed, but carries higher hypoglycemia risk and weight gain
- **DPP-4 inhibitor** is a neutral option (no hypoglycemia, no weight change) but less efficacious

## References
- Lipscombe L, Butalia S, Dasgupta K, et al. Pharmacologic Glycemic Management of Type 2 Diabetes in Adults: 2020 Update. Can J Diabetes. 2020;44(7):575-591.
- Diabetes Canada. Drugs for Glycemic Management of Type 2 Diabetes Interactive Decision Tool. https://guidelines.diabetes.ca/reduce-complications/pharmacology-t2

## How to Run
bash
python "Pharmacotherapy for Type 2 Diabetes (2020 update to the Diabetes Canada guidelines)/scripts/main.py" --patient_id <PATIENT_ID>
