---
name: CKD-EPI Equations for Glomerular Filtration Rate (GFR)
description: Calculates estimated GFR using CKD-EPI 2021 and 2009 creatinine-based equations, 2012 cystatin C, 2021 and 2012 creatinine-cystatin C combined equations, with outpatient baseline extraction for proper CKD staging, measured 24h CrCl comparison, and KDIGO AKI staging.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: baseline_eGFR_2021
    type: float
    description: Stable outpatient baseline eGFR using CKD-EPI 2021 race-free equation (mL/min/1.73m²)
  - name: current_eGFR_2021_cr
    type: float
    description: Current inpatient eGFR using CKD-EPI 2021 creatinine (may be unreliable during AKI)
  - name: current_eGFR_2021_cr_cys
    type: float
    description: Current eGFR using CKD-EPI 2021 creatinine-cystatin C combined (most accurate during AKI)
  - name: current_eGFR_2012_cys
    type: float
    description: Current eGFR using CKD-EPI 2012 cystatin C (less affected by acute changes)
  - name: eGFR_2009
    type: float
    description: Estimated GFR using CKD-EPI 2009 equation (mL/min/1.73m²)
  - name: ckd_stage
    type: string
    description: CKD stage based on stable outpatient baseline eGFR
  - name: aki_stage
    type: string
    description: KDIGO AKI stage based on comparison to outpatient baseline
  - name: measured_crcl
    type: float
    description: Measured 24h creatinine clearance normalized to 1.73m² (mL/min/1.73m²)
---

# CKD-EPI Equations for Glomerular Filtration Rate (GFR)

## Description
This calculator estimates glomerular filtration rate (GFR) using multiple CKD-EPI equations: the 2021 (Race-Free) and 2009 creatinine-based equations, the 2012 cystatin C equation, and the 2021 and 2012 creatinine-cystatin C combined equations. It automatically retrieves the outpatient baseline creatinine from admission records for proper CKD staging, compares estimated vs. measured 24h creatinine clearance, and provides KDIGO AKI staging using the stable outpatient baseline. When cystatin C is available, the combined creatinine-cystatin C equation provides the most accurate eGFR estimate during non-steady-state conditions (AKI).

## Clinical Use Case
- Assessing stable baseline kidney function in patients with AKI on CKD
- Determining correct CKD stage using pre-AKI (outpatient) creatinine
- Evaluating AKI severity using KDIGO criteria against outpatient baseline
- Medication dosing adjustments during non-steady-state (AKI) using measured CrCl
- Comparing estimated vs. measured GFR to assess reliability of eGFR
- Using cystatin C-based equations when creatinine-based eGFR is unreliable (non-steady-state)
- Long-term risk framing and prognosis in CKD patients

## Calculation Steps

### CKD-EPI 2021 (Race-Free) Creatinine Equation
**Males:**
- If Scr ≤ 0.9 mg/dL: eGFR = 142 × (Scr/0.9)^(-0.302) × 0.9938^Age
- If Scr > 0.9 mg/dL: eGFR = 142 × (Scr/0.9)^(-1.200) × 0.9938^Age

**Females:**
- If Scr ≤ 0.7 mg/dL: eGFR = 142 × (Scr/0.7)^(-0.241) × 0.9938^Age × 1.012
- If Scr > 0.7 mg/dL: eGFR = 142 × (Scr/0.7)^(-1.200) × 0.9938^Age × 1.012

### CKD-EPI 2012 Cystatin C Equation
**Males and Females:**
- eGFR = 133 × min(Scys/0.8, 1)^(-0.499) × max(Scys/0.8, 1)^(-1.328) × 0.996^Age × [0.932 if Female]

### CKD-EPI 2021 Creatinine-Cystatin C (Race-Free) Equation
**Males:**
- eGFR = 135 × min(Scr/0.9, 1)^(-0.144) × max(Scr/0.9, 1)^(-0.601) × min(Scys/0.8, 1)^(-0.322) × max(Scys/0.8, 1)^(-0.375) × 0.9959^Age

**Females:**
- eGFR = 135 × min(Scr/0.7, 1)^(-0.219) × max(Scr/0.7, 1)^(-0.601) × min(Scys/0.8, 1)^(-0.266) × max(Scys/0.8, 1)^(-0.375) × 0.9959^Age × 1.008

### CKD-EPI 2012 Creatinine-Cystatin C Equation
**Males:**
- eGFR = 135.5 × min(Scr/0.9, 1)^(-0.207) × max(Scr/0.9, 1)^(-0.601) × min(Scys/0.8, 1)^(-0.375) × max(Scys/0.8, 1)^(-0.711) × 0.9947^Age × [1.082 if Black]

**Females:**
- eGFR = 135.5 × min(Scr/0.7, 1)^(-0.248) × max(Scr/0.7, 1)^(-0.601) × min(Scys/0.8, 1)^(-0.375) × max(Scys/0.8, 1)^(-0.711) × 0.9947^Age × 0.969 × [1.082 if Black]

### CKD-EPI 2009 Creatinine Equation
**Males:**
- If Scr ≤ 0.9 mg/dL: eGFR = 141 × (Scr/0.9)^(-0.411) × 0.993^Age
- If Scr > 0.9 mg/dL: eGFR = 141 × (Scr/0.9)^(-1.209) × 0.993^Age
- If Black: multiply by 1.159

**Females:**
- If Scr ≤ 0.7 mg/dL: eGFR = 141 × (Scr/0.7)^(-0.329) × 0.993^Age × 1.018
- If Scr > 0.7 mg/dL: eGFR = 141 × (Scr/0.7)^(-1.209) × 0.993^Age × 1.018
- If Black: multiply by 1.159

### BSA Calculation (Du Bois formula)
BSA = 0.007184 × Height(cm)^0.725 × Weight(kg)^0.425

### Measured CrCl BSA Adjustment
CrCl_adjusted = CrCl_measured × (1.73 / BSA)

### KDIGO AKI Staging
- Stage 1: Scr increase ≥0.3 mg/dL within 48h OR 1.5-1.9x baseline within 7 days
- Stage 2: Scr increase 2.0-2.9x baseline
- Stage 3: Scr increase ≥3.0x baseline OR ≥4.0 mg/dL OR initiation of RRT

## Interpretation
- **eGFR ≥ 90**: G1 (Normal or high, with other evidence of kidney damage)
- **eGFR 60-89**: G2 (Mildly decreased)
- **eGFR 45-59**: G3a (Mildly to moderately decreased)
- **eGFR 30-44**: G3b (Moderately to severely decreased)
- **eGFR 15-29**: G4 (Severely decreased)
- **eGFR < 15**: G5 (Kidney failure)

### Key Clinical Principles
1. **CKD Staging** must use stable (outpatient) creatinine, not AKI-affected values
2. **eGFR during AKI** underestimates true GFR when creatinine is rising (non-steady-state)
3. **Cystatin C-based eGFR** is less affected by muscle mass and acute tubular changes than creatinine-based eGFR
4. **Combined Cr-CysC eGFR** is the most accurate estimate during non-steady-state conditions
5. **Measured 24h CrCl** is more reliable than eGFR during non-steady-state for medication dosing
6. **eGFR/CrCl ratio < 0.85** suggests eGFR underestimates true GFR (rising creatinine)
7. **eGFR/CrCl ratio > 1.15** suggests eGFR overestimates true GFR (falling creatinine or tubular secretion impairment)

## References
1. Inker LA, Eneanya ND, Coresh J, et al. New Creatinine- and Cystatin C-Based Equations to Estimate GFR without Race. N Engl J Med. 2021;385(19):1737-1749.
2. Inker LA, Schmid CH, Tighiouart H, et al. Estimating Glomerular Filtration Rate from Serum Creatinine and Cystatin C. N Engl J Med. 2012;367(20):1929-1930.
3. Levey AS, Stevens LA, Schmid CH, et al. A New Equation to Estimate Glomerular Filtration Rate. Ann Intern Med. 2009;150(9):604-612.
4. KDIGO Clinical Practice Guideline for Acute Kidney Injury. Kidney Int Suppl. 2012;2(1):1-138.
5. KDIGO 2024 Clinical Practice Guideline for the Evaluation and Management of CKD. Kidney Int. 2024;105(4S):S117-S314.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


The script will automatically:
1. Retrieve patient demographics (sex, ethnicity) from `patient_information`
2. Retrieve age from `visit_inpatient`
3. Extract outpatient baseline creatinine from `admission_record` text
4. Query all serum creatinine and cystatin C values from `laboratory_result`
5. Query measured 24h creatinine clearance
6. Retrieve height and weight from `vital_signs` for BSA calculation
7. Compute CKD-EPI 2021, 2009, 2012 CysC, and combined Cr-CysC eGFR
8. Determine CKD stage using the stable outpatient baseline
9. Perform KDIGO AKI staging against the outpatient baseline
10. Compare eGFR with measured CrCl and provide clinical interpretation
