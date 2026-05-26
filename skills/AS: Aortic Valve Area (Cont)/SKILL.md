---
name: AS: Aortic Valve Area (Cont)
description: Calculates aortic valve area using the continuity equation from echocardiographic measurements (LVOT diameter, LVOT VTI, and aortic valve VTI)
inputs:
  - name: lvot_diameter
    type: float
    description: Left ventricular outflow tract diameter in cm
  - name: lvot_vti
    type: float
    description: Left ventricular outflow tract velocity-time integral in cm
  - name: av_vti
    type: float
    description: Aortic valve velocity-time integral in cm
outputs:
  - name: aortic_valve_area
    type: float
    description: Calculated aortic valve area in cm²
  - name: severity
    type: string
    description: Severity classification of aortic stenosis
---

# AS: Aortic Valve Area (Cont)

## Description
Calculates the aortic valve area (AVA) using the continuity equation, which is the gold standard non-invasive method for quantifying aortic stenosis severity. The equation is based on the principle of conservation of mass — the stroke volume flowing through the LVOT must equal the stroke volume flowing through the stenotic aortic valve.

## Clinical Use Case
Used to quantify the severity of aortic stenosis on echocardiography when Doppler measurements are available. Essential for surgical planning and determining whether a patient meets criteria for severe aortic stenosis.

## Calculation Steps
1. Calculate LVOT cross-sectional area: LVOT Area = π × (LVOT diameter / 2)²
2. Calculate LVOT stroke volume: SV_LVOT = LVOT Area × LVOT VTI
3. Calculate aortic valve area: AVA = SV_LVOT / AV VTI

Formula: **AVA = (π × (LVOT_d/2)² × LVOT_VTI) / AV_VTI**

## Interpretation
| AVA (cm²) | Severity |
|-----------|----------|
| > 1.5     | Mild     |
| 1.0 – 1.5 | Moderate |
| < 1.0     | Severe   |
| < 0.7     | Very Severe / Critical |

- Severe AS: AVA < 1.0 cm² (or indexed AVA < 0.6 cm²/m²)
- Very Severe AS: AVA < 0.7 cm²

## References
- Baumgartner H, et al. 2017 ESC/EACTS Guidelines for the management of valvular heart disease. Eur Heart J. 2017;38(36):2739-2791.
- Otto CM, et al. 2020 ACC/AHA Guideline for the Management of Patients With Valvular Heart Disease. Circulation. 2021;143(5):e72-e227.

## How to Run
bash
python "AS: Aortic Valve Area (Cont)/scripts/main.py" --patient_id <PATIENT_ID>
