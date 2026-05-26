---
name: AS: Aortic Valve Area (Cont)
description: Calculates aortic valve area using the continuity equation from echocardiographic Doppler measurements (LVOT diameter, LVOT VTI, and aortic valve VTI)
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve echocardiography data from the EHR
outputs:
  - name: lvot_area
    type: float
    description: Cross-sectional area of the left ventricular outflow tract in cm²
  - name: aortic_valve_area
    type: float
    description: Calculated aortic valve area in cm²
  - name: severity
    type: string
    description: Severity classification of aortic stenosis based on valve area
---

# AS: Aortic Valve Area (Continuity Equation)

## Description
Calculates the aortic valve area (AVA) using the continuity equation, which is the gold standard non-invasive method for quantifying aortic stenosis severity. The principle is based on conservation of mass: flow through the LVOT equals flow through the aortic valve.

## Clinical Use Case
Used in the evaluation of aortic stenosis severity when echocardiographic Doppler measurements are available. Essential for determining whether a patient has mild, moderate, or severe aortic stenosis, which impacts management decisions—particularly in the setting of cardiogenic shock, where critical AS may preclude certain afterload-reducing strategies.

## Calculation Steps
1. **Retrieve echo measurements**: LVOT diameter (cm), LVOT VTI (cm), and Aortic Valve VTI (cm) from echocardiography report.
2. **Calculate LVOT cross-sectional area**: 
   - LVOT Area = π × (LVOT diameter / 2)²
3. **Apply the continuity equation**:
   - AVA = (LVOT Area × LVOT VTI) / Aortic Valve VTI
4. **Classify severity**:
   - Normal: > 3.0 cm²
   - Mild AS: > 1.5 cm²
   - Moderate AS: 1.0–1.5 cm²
   - Severe AS: 0.6–1.0 cm² (or < 1.0 cm²)
   - Critical AS: < 0.6 cm²

## Interpretation
- **AVA > 1.5 cm²**: Mild AS — usually asymptomatic, no intervention needed
- **AVA 1.0–1.5 cm²**: Moderate AS — monitor for progression
- **AVA 0.6–1.0 cm²**: Severe AS — consider intervention, especially if symptomatic
- **AVA < 0.6 cm²**: Critical AS — high risk, intervention typically indicated
- In low-output states (low cardiac output), the calculated AVA may appear smaller than the true anatomic area (low-flow, low-gradient AS). Dobutamine stress echo may be needed to differentiate.

## How to Run
bash
python AS\ -\ Aortic\ Valve\ Area\ \(Cont\)/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Baumgartner H, et al. 2017 ESC/EACTS Guidelines for the management of valvular heart disease. Eur Heart J. 2017;38(36):2739-2791.
2. Otto CM, et al. 2020 ACC/AHA Guideline for the Management of Patients With Valvular Heart Disease. Circulation. 2021;143(5):e72-e227.
3. Skjaerpe T, et al. Factors influencing the continuity equation for calculating aortic valve area. J Am Coll Cardiol. 1988;12(4):1051-1058.