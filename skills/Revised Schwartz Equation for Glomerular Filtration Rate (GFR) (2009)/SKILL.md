---
name: Revised Schwartz Equation for Glomerular Filtration Rate (GFR) (2009)
description: Pediatric GFR estimation using the Revised Schwartz Equation (2009) with IDMS-standardized creatinine. Used for children and adolescents aged 1-18 years.
inputs:
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: serum_creatinine_mg_dL
    type: float
    description: Serum creatinine in mg/dL (IDMS-standardized assay)
outputs:
  - name: eGFR
    type: float
    description: Estimated glomerular filtration rate in mL/min/1.73m²
---

# Revised Schwartz Equation for Glomerular Filtration Rate (GFR) (2009)

## Description
The Revised Schwartz Equation (2009) is a bedside formula for estimating GFR in pediatric patients (ages 1–18 years). It was developed as an update to the original Schwartz equation to account for the standardization of serum creatinine assays to IDMS (Isotope Dilution Mass Spectrometry) traceability, which lowered measured creatinine values and necessitated a new coefficient.

## Clinical Use Case
- Estimating GFR in children and adolescents (ages 1–18) with kidney disease
- Medication dosing adjustments in pediatric patients with impaired renal function
- Monitoring progression of kidney disease in pediatric populations
- CKD staging in children using the KDIGO classification

## Calculation Steps
1. Obtain the patient's height in centimeters
2. Obtain the patient's serum creatinine in mg/dL (must be from an IDMS-standardized assay)
3. Apply the Revised Schwartz formula:

**eGFR = 0.413 × (Height_cm / Serum_Creatinine_mg_dL)**

The result is expressed in mL/min/1.73m².

### Unit Conversions
- If creatinine is in µmol/L: divide by 88.4 to convert to mg/dL
- If height is in inches: multiply by 2.54 to convert to cm

## Interpretation
| eGFR (mL/min/1.73m²) | CKD Stage | Category |
|-----------------------|-----------|----------|
| ≥ 90 | G1 | Normal or high (if other markers of kidney damage present) |
| 60–89 | G2 | Mildly decreased |
| 45–59 | G3a | Mildly to moderately decreased |
| 30–44 | G3b | Moderately to severely decreased |
| 15–29 | G4 | Severely decreased |
| < 15 | G5 | Kidney failure |

### Important Notes
- This equation is validated for children aged 1–18 years
- It is NOT appropriate for adults (use CKD-EPI or MDRD instead)
- The coefficient 0.413 assumes IDMS-standardized creatinine assays
- For non-IDMS creatinine assays, the original Schwartz constant (0.55 for children, 0.70 for adolescent males) should be used
- The equation is less accurate at very low or very high GFR values
- In acutely changing renal function, static estimates may not reflect real-time filtration capacity

## How to Run
bash
python "Revised Schwartz Equation for Glomerular Filtration Rate (GFR) (2009)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Schwartz GJ, Muñoz A, Schneider MF, et al. New equations to estimate GFR in children with CKD. J Am Soc Nephrol. 2009;20(3):629-637. doi:10.1681/ASN.2008030287
- KDIGO 2012 Clinical Practice Guideline for the Evaluation and Management of Chronic Kidney Disease
