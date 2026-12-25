---
name: Mean Arterial Pressure (MAP)
description: Calculates Mean Arterial Pressure from systolic and diastolic blood pressure readings to assess organ perfusion status
inputs:
  - name: systolic_pressure
    type: float
    description: Systolic blood pressure in mmHg
  - name: diastolic_pressure
    type: float
    description: Diastolic blood pressure in mmHg
outputs:
  - name: map_value
    type: float
    description: Mean Arterial Pressure in mmHg
  - name: perfusion_status
    type: string
    description: Assessment of perfusion adequacy based on MAP thresholds
---

# Mean Arterial Pressure (MAP)

## Description
Mean Arterial Pressure (MAP) is the average arterial pressure throughout one cardiac cycle, systole and diastole. It is a key hemodynamic parameter used to assess organ perfusion adequacy.

## Clinical Use Case
MAP is critical in ICU settings for:
- Assessing end-organ perfusion adequacy
- Guiding vasopressor therapy
- Evaluating patients with hypotension, shock, or acute kidney injury
- Determining if renal hypoperfusion may be contributing to AKI

## Calculation Steps
MAP = Diastolic BP + 1/3 × (Systolic BP - Diastolic BP)

This can also be expressed as:
MAP = (2 × Diastolic BP + Systolic BP) / 3

## Interpretation
- **MAP ≥ 65 mmHg**: Generally considered adequate for organ perfusion
- **MAP 60-65 mmHg**: Borderline perfusion; may be insufficient for patients with chronic hypertension or existing organ injury
- **MAP < 60 mmHg**: Inadequate perfusion; high risk of organ ischemia, particularly renal
- **MAP < 55 mmHg**: Critical hypoperfusion; urgent intervention required

### Clinical Relevance to AKI
- Sustained MAP < 65 mmHg is associated with pre-renal azotemia progressing to intrinsic AKI
- In patients with AKI, a MAP target of 65-70 mmHg (or higher in chronically hypertensive patients) is recommended to prevent further ischemic injury

## How to Run
bash
python "Mean Arterial Pressure (MAP)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Surviving Sepsis Campaign Guidelines
- KDIGO Clinical Practice Guidelines for Acute Kidney Injury
- MDCalc: Mean Arterial Pressure