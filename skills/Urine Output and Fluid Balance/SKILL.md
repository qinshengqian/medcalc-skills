---
name: Urine Output and Fluid Balance
description: Calculates hourly urine output per kg, fluid balance, and assesses oliguria criteria and KDIGO AKI staging based on urine output and creatinine changes.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
outputs:
  - name: urine_output_rate_ml_kg_h
    type: float
    description: Hourly urine output per kilogram of body weight (mL/kg/h)
  - name: total_urine_output_ml
    type: float
    description: Total urine output in mL over the measurement period
  - name: total_intake_ml
    type: float
    description: Total fluid intake in mL
  - name: net_fluid_balance_ml
    type: float
    description: Net fluid balance (intake - output) in mL
  - name: net_fluid_balance_ml_kg
    type: float
    description: Net fluid balance per kilogram of body weight (mL/kg)
  - name: is_oliguric
    type: boolean
    description: Whether the patient meets oliguria criteria (<0.5 mL/kg/h)
  - name: kdigo_uo_stage
    type: string
    description: KDIGO AKI stage based on urine output criteria
  - name: creatinine_current
    type: float
    description: Most recent serum creatinine in mg/dL
  - name: creatinine_baseline
    type: float
    description: Baseline serum creatinine in mg/dL
  - name: creatinine_ratio
    type: float
    description: Ratio of current to baseline creatinine
  - name: kdigo_creatinine_stage
    type: string
    description: KDIGO AKI stage based on creatinine criteria
  - name: kdigo_overall_stage
    type: string
    description: Overall KDIGO AKI stage (worst of urine output and creatinine)
---

# Urine Output and Fluid Balance

## Description
This calculator evaluates a patient's urine output rate, fluid balance, and determines whether they meet criteria for oliguria based on KDIGO guidelines. It also assesses KDIGO AKI staging using both urine output and creatinine criteria.

## Clinical Use Case
Used in ICU and acute care settings to:
- Assess whether a patient is oliguric (<0.5 mL/kg/h)
- Calculate net fluid balance
- Stage acute kidney injury using KDIGO criteria
- Guide fluid management and renal replacement therapy decisions

## Calculation Steps

### 1. Urine Output Rate
- Urine Output Rate (mL/kg/h) = Total Urine Output (mL) / [Hours of Measurement × Weight (kg)]
- For a 24-hour period: = Total Urine Output / (24 × Weight)

### 2. Fluid Balance
- Net Fluid Balance (mL) = Total Intake (mL) - Total Output (mL)
- Net Fluid Balance (mL/kg) = Net Fluid Balance / Weight (kg)

### 3. Oliguria Assessment
- Oliguria: urine output < 0.5 mL/kg/h for > 6 hours
- Severe oliguria: urine output < 0.3 mL/kg/h for > 24 hours or anuria < 12 hours

### 4. KDIGO AKI Staging

**Urine Output Criteria:**
- Stage 1: < 0.5 mL/kg/h for > 6 consecutive hours
- Stage 2: < 0.5 mL/kg/h for > 12 hours
- Stage 3: < 0.3 mL/kg/h for > 24 hours OR anuria for > 12 hours

**Creatinine Criteria:**
- Stage 1: 1.5–1.9× baseline OR ≥ 0.3 mg/dL increase
- Stage 2: 2.0–2.9× baseline
- Stage 3: ≥ 3.0× baseline OR ≥ 4.0 mg/dL OR initiation of RRT

**Overall KDIGO Stage**: The worst stage from either criteria applies.

## Interpretation
- A urine output rate < 0.5 mL/kg/h indicates oliguria and warrants clinical attention
- A positive fluid balance > 10% of body weight (i.e., > ~80 mL/kg for an 80 kg patient) suggests significant fluid overload
- KDIGO Stage 3 AKI may require renal replacement therapy

## References
- KDIGO Clinical Practice Guideline for Acute Kidney Injury (2012)
- Kidney International Supplements, Vol 2, Issue 1, March 2012

## How to Run
bash
python "Urine Output and Fluid Balance/scripts/main.py" --patient_id <PATIENT_ID>
