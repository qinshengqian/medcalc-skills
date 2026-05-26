---
name: AR: Quantification (Volumetric)
description: Quantifies aortic regurgitation severity using the volumetric method based on echocardiographic measurements of LVOT and mitral valve stroke volumes.
inputs:
  - name: lvot_diameter
    type: float
    description: Left ventricular outflow tract diameter in cm
  - name: lvot_vti
    type: float
    description: Maximal LV outflow tract velocity-time integral in cm
  - name: mv_annulus_diameter
    type: float
    description: Mitral valve annulus diameter in cm
  - name: mv_vti
    type: float
    description: Maximal mitral valve velocity-time integral in cm
outputs:
  - name: lv_stroke_volume
    type: float
    description: Left ventricular stroke volume calculated from LVOT (mL)
  - name: mv_stroke_volume
    type: float
    description: Mitral valve stroke volume (mL)
  - name: regurgitant_volume
    type: float
    description: Aortic regurgitant volume (mL); negative values indicate no AR
  - name: regurgitant_fraction
    type: float
    description: Aortic regurgitant fraction (%); negative values indicate no AR
---

# AR: Quantification (Volumetric)

## Description
The AR: Quantification (Volumetric) calculator quantifies aortic regurgitation (AR) severity using the volumetric method based on echocardiographic measurements. It calculates the difference between left ventricular outflow tract (LVOT) stroke volume and mitral valve (MV) stroke volume to determine the aortic regurgitant volume and regurgitant fraction.

## Clinical Use Case
This calculator is used when evaluating patients with suspected or known aortic regurgitation via echocardiography. It helps grade AR severity and guide clinical management decisions, including timing of surgical intervention.

## Calculation Steps
1. **Calculate LV Stroke Volume (LVOT-based):** LV SV = π × (LVOT diameter / 2)² × LVOT VTI
2. **Calculate MV Stroke Volume:** MV SV = π × (MV annulus diameter / 2)² × MV VTI
3. **Data Quality Validation:** If MV SV > LVOT SV (physiologically impossible for AR, as LVOT carries forward + regurgitant flow), the LVOT and MV measurement pairs are likely swapped in the EHR. Auto-correction is applied by exchanging the measurement pairs.
4. **Calculate Aortic Regurgitant Volume:** AR Volume = LV SV - MV SV
5. **Calculate Regurgitant Fraction:** AR Fraction = (AR Volume / LV SV) × 100%

## Interpretation
- **Mild AR:** Regurgitant volume < 30 mL/beat; Regurgitant fraction < 30%
- **Moderate AR:** Regurgitant volume 30–59 mL/beat; Regurgitant fraction 30–49%
- **Severe AR:** Regurgitant volume ≥ 60 mL/beat; Regurgitant fraction ≥ 50%
- **Negative regurgitant volume/fraction:** Indicates no aortic regurgitation; MV stroke volume exceeds LVOT stroke volume, ruling out significant AR.

## How to Run
bash
python "AR- Quantification (Volumetric)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Bonow RO, Carabello BA et al. ACC/AHA 2006 Guidelines for the Management of Patients With Valvular Heart Disease. Circulation 2006;114(5):e84-231.
- Oh J, Seward JB, Tajik AJ. The Echo Manual, 3rd edition. Lippincott, Williams & Wilkins, 2007.