---
name: AS: Aortic Valve Area (Gorlin)
description: Calculates aortic valve area using the Gorlin formula from cardiac catheterization hemodynamic data including cardiac output, heart rate, systolic ejection period, and mean transaortic gradient.
inputs:
  - name: cardiac_output
    type: float
    description: Cardiac output in L/min (typically from Fick method or thermodilution)
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: sep
    type: float
    description: Systolic ejection period in seconds per beat
  - name: mean_gradient
    type: float
    description: Mean transaortic gradient in mmHg
outputs:
  - name: aortic_valve_area
    type: float
    description: Aortic valve area in cm²
  - name: severity
    type: string
    description: AS severity classification (Mild/Moderate/Severe)
---

# AS: Aortic Valve Area (Gorlin)

## Description
The Gorlin formula calculates the aortic valve area (AVA) from invasive hemodynamic data obtained during cardiac catheterization. It is the gold standard for quantifying aortic stenosis severity when echocardiographic data is equivocal or low-flow/low-gradient physiology is suspected.

## Clinical Use Case
Used to confirm severity of aortic stenosis, particularly in:
- Low-flow/low-gradient aortic stenosis with preserved or reduced EF
- Discordant echocardiographic findings
- Pre-operative evaluation for aortic valve replacement
- Differentiating true severe AS from pseudo-severe AS

## Calculation Steps
1. Obtain cardiac output (CO) in L/min via Fick method or thermodilution
2. Convert CO to mL/min: CO_mL = CO × 1000
3. Apply the Gorlin formula:
   **AVA = CO_mL / (HR × SEP × 44.3 × √(mean_gradient))**
   Where:
   - HR = heart rate (bpm)
   - SEP = systolic ejection period (sec/beat)
   - 44.3 = Gorlin constant for the aortic valve
   - mean_gradient = mean transaortic pressure gradient (mmHg)

## Interpretation
- **AVA > 1.5 cm²**: Mild AS
- **AVA 1.0–1.5 cm²**: Moderate AS
- **AVA < 1.0 cm²**: Severe AS
- **AVA < 0.6 cm²**: Very severe / critical AS

In low-flow states (stroke volume index < 35 mL/m²), the Gorlin-derived AVA may better reflect true stenosis severity than gradient-based echocardiographic assessment.

## How to Run
bash
python "AS Aortic Valve Area Gorlin/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Gorlin R, Gorlin SG. Hydraulic formula for calculation of the area of the stenotic mitral valve, other cardiac valves, and central circulatory shunts. Am Heart J. 1951;41(1):1-29.
- Vahanian A, et al. 2021 ESC/EACTS Guidelines for the management of valvular heart disease. Eur Heart J. 2022;43(7):561-632.