---
name: MDRD GFR Equation
description: Estimates glomerular filtration rate (GFR) using the 4-variable MDRD (Modification of Diet in Renal Disease) equation based on serum creatinine, age, sex, and race. Uses stable baseline creatinine for CKD staging when AKI is present.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: gfr
    type: float
    description: Estimated GFR in mL/min/1.73m²
  - name: ckd_stage
    type: string
    description: CKD stage based on GFR value
---

# MDRD GFR Equation

## Description
The 4-variable MDRD (Modification of Diet in Renal Disease) equation estimates glomerular filtration rate (GFR) using serum creatinine, age, sex, and race. When AKI is present (creatinine rising), the calculator automatically extracts the stable outpatient baseline creatinine from the admission record and uses it for CKD staging, as MDRD is not validated for non-steady-state creatinine.

## Clinical Use Case
- CKD staging and monitoring in adults using stable baseline creatinine
- Cross-checking CKD stage against CKD-EPI estimates
- Drug dosing adjustments in patients with renal impairment (when SCr is at steady state)
- Not recommended for use in AKI for current GFR estimation; use keGFR or measured CrCl instead

## Calculation Steps
1. Retrieve patient age and sex from visit_inpatient table
2. Retrieve all serum creatinine values from laboratory_result table
3. Extract outpatient baseline creatinine from admission_record text using pattern matching
4. Determine race (if available); default to non-Black if not documented
5. If SCr is rising or outpatient baseline is available:
   - Calculate baseline MDRD GFR using stable baseline SCr (for CKD staging)
   - Calculate current MDRD GFR using most recent SCr (shown as unreliable during AKI)
6. Apply the 4-variable MDRD equation:
   - GFR = 175 × Scr^(-1.154) × Age^(-0.203) × [0.742 if female] × [1.212 if Black]
7. Classify CKD stage based on baseline GFR result

## Interpretation
| GFR (mL/min/1.73m²) | CKD Stage | Description |
|---------------------|-----------|-------------|
| ≥ 90 | G1 | Normal or high |
| 60–89 | G2 | Mildly decreased |
| 45–59 | G3a | Mildly to moderately decreased |
| 30–44 | G3b | Moderately to severely decreased |
| 15–29 | G4 | Severely decreased |
| < 15 | G5 | Kidney failure |

## Limitations
- Less accurate than CKD-EPI at GFR > 60 mL/min/1.73m²
- Not validated for use in acute kidney injury (AKI)
- Underestimates GFR in healthy individuals
- Not validated in children, pregnant women, or very elderly (>85 years)
- When SCr is rising, MDRD GFR underestimates true GFR

## References
- Levey AS, et al. A more accurate method to estimate glomerular filtration rate from serum creatinine: a new prediction equation. Modification of Diet in Renal Disease Study Group. Ann Intern Med. 1999;130(6):461-470.
- Levey AS, et al. Using standardized serum creatinine values in the modification of diet in renal disease study equation for estimating glomerular filtration rate. Ann Intern Med. 2006;145(4):247-254.

## How to Run
bash
python "MDRD GFR Equation/scripts/main.py" --patient_id <PATIENT_ID>
