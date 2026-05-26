---
name: KDIGO Clinical Practice Guideline for Acute Kidney Injury
description: Stages acute kidney injury severity based on serum creatinine changes and urine output criteria per KDIGO 2012 guidelines, and evaluates need for kinetic GFR estimation.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data retrieval
outputs:
  - name: aki_diagnosed
    type: boolean
    description: Whether AKI criteria are met
  - name: aki_stage_creatinine
    type: integer
    description: KDIGO AKI stage by creatinine criteria (1, 2, or 3)
  - name: aki_stage_urine_output
    type: integer
    description: KDIGO AKI stage by urine output criteria (1, 2, or 3)
  - name: aki_stage_final
    type: integer
    description: Overall KDIGO AKI stage (worst of creatinine and urine output)
  - name: creatinine_ratio
    type: float
    description: Ratio of current creatinine to baseline
  - name: creatinine_delta_48h
    type: float
    description: Maximum creatinine increase within any 48-hour window (mg/dL)
  - name: urine_output_rate_ml_kg_h
    type: float
    description: Urine output rate in mL/kg/h
  - name: kinetic_gfr_needed
    type: boolean
    description: Whether kinetic GFR estimation is recommended due to non-steady-state creatinine
---

# KDIGO Clinical Practice Guideline for Acute Kidney Injury

## Description
The KDIGO (Kidney Disease: Improving Global Outcomes) 2012 Clinical Practice Guideline for Acute Kidney Injury provides a standardized framework for diagnosing and staging AKI based on serum creatinine changes and urine output criteria.

## Clinical Use Case
This calculator is used when a patient has a rising serum creatinine and/or decreasing urine output to:
1. Determine whether AKI criteria are met
2. Stage the severity of AKI (Stage 1, 2, or 3)
3. Assess whether renal function is in flux and kinetic GFR estimation is needed for drug dosing

## Calculation Steps

### Step 1: AKI Diagnosis
AKI is diagnosed when ANY of the following criteria are met:
1. **Creatinine 48h criterion**: Increase in SCr by ≥0.3 mg/dL within any 48-hour period
2. **Creatinine 7-day criterion**: Increase in SCr to ≥1.5 times baseline within 7 days
3. **Urine output criterion**: Urine output <0.5 mL/kg/h for 6-12 hours

### Step 2: AKI Staging by Serum Creatinine
- **Stage 1**: SCr 1.5–1.9 times baseline OR increase ≥0.3 mg/dL
- **Stage 2**: SCr 2.0–2.9 times baseline
- **Stage 3**: SCr ≥3.0 times baseline OR increase ≥4.0 mg/dL OR initiation of renal replacement therapy

### Step 3: AKI Staging by Urine Output
- **Stage 1**: UO <0.5 mL/kg/h for 6–12 hours
- **Stage 2**: UO <0.5 mL/kg/h for ≥12 hours
- **Stage 3**: UO <0.3 mL/kg/h for ≥24 hours OR anuria ≥12 hours

### Step 4: Overall AKI Stage
The final stage is the worse of the creatinine-based and urine output-based stages.

### Step 5: Kinetic GFR Assessment
If creatinine is changing rapidly (ΔCr ≥0.3 mg/dL/day), the patient is in a non-steady state, and standard eGFR equations (CKD-EPI, MDRD) will overestimate true GFR. A kinetic eGFR approach should be used for drug dosing.

## Interpretation
- **Stage 1**: Mild AKI — close monitoring, avoid nephrotoxins, optimize volume status
- **Stage 2**: Moderate AKI — heightened monitoring, consider nephrology consultation
- **Stage 3**: Severe AKI — immediate nephrology involvement, consider RRT
- **Kinetic GFR needed**: When creatinine is actively changing, use kinetic eGFR for carboplatin and other renally-cleared drug dosing rather than steady-state equations

## References
1. KDIGO Clinical Practice Guideline for Acute Kidney Injury. Kidney Int Suppl. 2012;2(1):1-138.
2. Chen S. Retooling the creatinine clearance equation to estimate kinetic GFR when the plasma creatinine is changing acutely. J Am Soc Nephrol. 2013;24(6):877-888.

## How to Run
bash
python "KDIGO Clinical Practice Guideline for Acute Kidney Injury/scripts/main.py" --patient_id <PATIENT_ID>
