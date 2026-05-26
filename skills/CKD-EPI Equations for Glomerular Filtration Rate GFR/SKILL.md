---
name: CKD-EPI Equations for Glomerular Filtration Rate (GFR)
description: Calculates estimated GFR using CKD-EPI 2021 (race-free) and 2012 (with race) creatinine-based equations, with interpretation and comparison to measured creatinine clearance.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data retrieval
outputs:
  - name: eGFR_2021
    type: float
    description: Estimated GFR using CKD-EPI 2021 race-free creatinine equation (mL/min/1.73m²)
  - name: eGFR_2012
    type: float
    description: Estimated GFR using CKD-EPI 2012 creatinine equation with race (mL/min/1.73m²)
  - name: ckd_stage
    type: string
    description: CKD stage based on eGFR category
  - name: albuminuria_category
    type: string
    description: Albuminuria category (A1/A2/A3) based on UACR
---

# CKD-EPI Equations for Glomerular Filtration Rate (GFR)

## Description
Calculates estimated glomerular filtration rate (eGFR) using both the CKD-EPI 2021 (race-free) and 2012 (with race) creatinine-based equations. Also compares with measured creatinine clearance and provides clinical interpretation including CKD staging and risk assessment.

## Clinical Use Case
Used to assess kidney function in patients with chronic kidney disease, acute kidney injury, or for medication dosing. Particularly useful when creatinine is changing rapidly and the clinician needs to understand the discrepancy between estimated and measured GFR.

## Calculation Steps

### CKD-EPI 2021 (Race-Free) Creatinine Equation
**Males:**
- Scr ≤ 0.9 mg/dL: eGFR = 142 × (Scr/0.9)^(-0.302) × 0.9938^Age
- Scr > 0.9 mg/dL: eGFR = 142 × (Scr/0.9)^(-1.200) × 0.9938^Age

**Females:**
- Scr ≤ 0.7 mg/dL: eGFR = 142 × (Scr/0.7)^(-0.241) × 0.9938^Age × 1.012
- Scr > 0.7 mg/dL: eGFR = 142 × (Scr/0.7)^(-1.200) × 0.9938^Age × 1.012

### CKD-EPI 2012 Creatinine Equation (with race)
**Males:**
- Scr ≤ 0.9 mg/dL: eGFR = 141 × (Scr/0.9)^(-0.411) × 0.993^Age × (1.159 if Black)
- Scr > 0.9 mg/dL: eGFR = 141 × (Scr/0.9)^(-1.209) × 0.993^Age × (1.159 if Black)

**Females:**
- Scr ≤ 0.7 mg/dL: eGFR = 141 × (Scr/0.7)^(-0.329) × 0.993^Age × 1.018 × (1.159 if Black)
- Scr > 0.7 mg/dL: eGFR = 141 × (Scr/0.7)^(-1.209) × 0.993^Age × 1.018 × (1.159 if Black)

### BSA-normalized Measured Creatinine Clearance
CrCl_corrected = Measured_CrCl × (Patient_BSA / 1.73)
Where BSA = 0.007184 × Height(cm)^0.725 × Weight(kg)^0.425

## Interpretation

### CKD Staging by eGFR
| Category | eGFR (mL/min/1.73m²) | Description |
|----------|----------------------|-------------|
| G1 | ≥90 | Normal or high |
| G2 | 60-89 | Mildly decreased |
| G3a | 45-59 | Mildly to moderately decreased |
| G3b | 30-44 | Moderately to severely decreased |
| G4 | 15-29 | Severely decreased |
| G5 | <15 | Kidney failure |

### Albuminuria Categories
| Category | UACR (mg/g) | Description |
|----------|-------------|-------------|
| A1 | <30 | Normal to mildly increased |
| A2 | 30-299 | Moderately increased |
| A3 | ≥300 | Severely increased |

## How to Run
bash
python "CKD-EPI Equations for Glomerular Filtration Rate GFR/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Inker LA, Eneanya ND, Coresh J, et al. New Creatinine- and Cystatin C-Based Equations to Estimate GFR without Race. N Engl J Med. 2021;385(19):1737-1749.
2. Levey AS, Stevens LA, Schmid CH, et al. A New Equation to Estimate Glomerular Filtration Rate. Ann Intern Med. 2009;150(9):604-612.
3. KDIGO 2024 Clinical Practice Guideline for the Evaluation and Management of CKD.
