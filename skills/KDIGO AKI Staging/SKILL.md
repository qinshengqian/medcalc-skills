---
name: KDIGO AKI Staging
description: Classification of acute kidney injury (AKI) severity using KDIGO criteria based on serum creatinine changes and urine output
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: aki_stage
    type: integer
    description: KDIGO AKI stage (0=no AKI, 1, 2, or 3)
  - name: creatinine_stage
    type: integer
    description: AKI stage based on serum creatinine criteria
  - name: urine_output_stage
    type: integer
    description: AKI stage based on urine output criteria
  - name: peak_creatinine
    type: float
    description: Highest serum creatinine value during assessment period (mg/dL)
  - name: baseline_creatinine
    type: float
    description: Baseline serum creatinine used for comparison (mg/dL)
  - name: creatinine_ratio
    type: float
    description: Ratio of peak creatinine to baseline creatinine
  - name: urine_output_rate
    type: float
    description: Urine output rate in mL/kg/hr
---

# KDIGO AKI Staging

## Description
The KDIGO (Kidney Disease: Improving Global Outcomes) AKI staging system classifies the severity of acute kidney injury based on two criteria:
1. **Serum creatinine** changes from baseline
2. **Urine output** over a defined time period

The overall AKI stage is determined by the higher of the two criteria stages.

## Clinical Use Case
Use this calculator when assessing a patient with suspected or confirmed acute kidney injury to:
- Determine the severity of AKI
- Guide the urgency of nephrology consultation
- Inform management decisions (fluid resuscitation, medication adjustments, renal replacement therapy)

## KDIGO AKI Definition
AKI is diagnosed when **any** of the following are met:
- Increase in serum creatinine by ≥0.3 mg/dL within 48 hours
- Increase in serum creatinine to ≥1.5 times baseline within 7 days
- Urine volume <0.5 mL/kg/hr for 6 hours

## KDIGO AKI Staging Criteria

| Stage | Serum Creatinine | Urine Output |
|-------|-----------------|--------------|
| 1 | 1.5–1.9x baseline OR ≥0.3 mg/dL increase within 48h | <0.5 mL/kg/hr for 6–12 hours |
| 2 | 2.0–2.9x baseline | <0.5 mL/kg/hr for ≥12 hours |
| 3 | 3.0x baseline OR ≥4.0 mg/dL with acute increase ≥0.5 mg/dL OR initiation of RRT | <0.3 mL/kg/hr for ≥24 hours OR anuria ≥12 hours |

## Calculation Steps
1. Retrieve serum creatinine values from laboratory results
2. Identify baseline creatinine using the following priority:
   - Lowest creatinine value from lab results (if multiple values exist)
   - If only one lab value exists and it equals peak, parse baseline from clinical notes (present_illness in admission_record)
   - Manual override via `--baseline_cr` argument
3. Identify peak creatinine during the assessment window (48 hours for absolute increase, 7 days for ratio)
4. Calculate the creatinine ratio (peak / baseline)
5. Calculate absolute creatinine increase within 48 hours
6. Determine creatinine-based stage
7. Retrieve urine output and weight data from vital_signs
8. Determine urine output duration using the following priority:
   - Parse from clinical notes (e.g., "over the last 6 hours")
   - Manual override via `--urine_duration_hours` argument
   - Default to 12 hours (typical nursing shift)
9. Calculate urine output rate (mL/kg/hr)
10. Determine urine output-based stage
11. Overall AKI stage = max(creatinine_stage, urine_output_stage)

## Interpretation
- **Stage 1**: Mild AKI - Increase monitoring, consider fluid challenge, review nephrotoxic medications
- **Stage 2**: Moderate AKI - Close monitoring, likely nephrology consultation, avoid nephrotoxins, optimize hemodynamics
- **Stage 3**: Severe AKI - Urgent nephrology consultation, prepare for possible renal replacement therapy

## References
- KDIGO Clinical Practice Guideline for Acute Kidney Injury. Kidney Int Suppl. 2012;2(1):1-138.
- Kellum JA, et al. Acute Kidney Injury. Nat Rev Dis Primers. 2021;7:52.

## How to Run
bash
# Basic usage (baseline from EHR data)
python "KDIGO AKI Staging/scripts/main.py" --patient_id <PATIENT_ID>

# With clinical baseline creatinine override (when baseline is from clinical history)
python "KDIGO AKI Staging/scripts/main.py" --patient_id <PATIENT_ID> --baseline_cr 1.1

# With urine output collection duration override
python "KDIGO AKI Staging/scripts/main.py" --patient_id <PATIENT_ID> --baseline_cr 1.1 --urine_duration_hours 12


### Optional Arguments
- `--baseline_cr`: Override baseline creatinine (mg/dL) from clinical history when not available in EHR
- `--urine_duration_hours`: Override urine output collection duration in hours (default: 12)