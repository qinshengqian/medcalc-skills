---
name: AR Quantification (Volumetric)
description: Quantifies aortic regurgitation severity using the volumetric method. Primary method: LVOT-MV comparison (LVOT SV = Total SV, MV Inflow = Forward SV). Secondary/comparison: Teichholz vs LVOT forward SV.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for echocardiographic measurements.
outputs:
  - name: total_sv
    type: float
    description: Total stroke volume (LVOT) in mL/beat
  - name: forward_sv
    type: float
    description: Forward stroke volume (MV inflow) in mL/beat
  - name: regurgitant_volume
    type: float
    description: Regurgitant volume in mL/beat
  - name: regurgitant_fraction
    type: float
    description: Regurgitant fraction as a percentage
  - name: severity
    type: string
    description: AR severity classification (Mild/Moderate/Severe)
---

# AR Quantification (Volumetric)

## Description
The volumetric method quantifies aortic regurgitation (AR) severity by comparing total stroke volume against forward stroke volume. Two approaches are implemented:

1. **LVOT-MV Method (Primary)**: Total SV = LVOT Area × LVOT VTI (all blood exiting the aortic valve, including regurgitant flow); Forward SV = MV Area × MV VTI (net forward flow through the mitral valve). Regurgitant Volume = Total SV − Forward SV. This is the preferred volumetric approach when both LVOT and mitral inflow data are available and there is no significant mitral regurgitation.

2. **Teichholz Method (Comparison)**: Total SV derived from LV dimensions (LVEDD/LVESD) using the Teichholz formula, compared against LVOT forward SV. This method is provided as a comparison but is known to underestimate volumes in dilated ventricles with systolic dysfunction, making it unreliable in many AR patients.

## Clinical Use Case
This calculator is used when echocardiographic measurements (LVOT diameter/VTI, mitral annulus diameter/VTI) are available to quantify the hemodynamic burden of aortic regurgitation. It is particularly useful for confirming severity grades suggested by color Doppler or PISA methods, and for surgical decision-making in acute severe AR with hemodynamic compromise.

## Calculation Steps

### Primary: LVOT-MV Volumetric Method
The direction of comparison depends on whether significant AS is present:

**Isolated AR (LVOT SV ≥ MV SV)**:
1. **LVOT Area**: Area = π × (d_LVOT / 2)²
2. **Total SV (LVOT)**: Total SV = LVOT Area × LVOT VTI (includes regurgitant flow)
3. **MV Area**: Area = π × (d_MV / 2)²
4. **Forward SV (MV)**: Forward SV = MV Area × MV VTI
5. **Regurgitant Volume**: RV = Total SV (LVOT) − Forward SV (MV)
6. **Regurgitant Fraction**: RF = (RV / Total SV) × 100%

**Mixed AS+AR (LVOT SV < MV SV)**:
When the LVOT SV is less than the MV inflow SV, this indicates that the stenotic valve restricts antegrade flow. In this context:
1. **MV Area**: Area = π × (d_MV / 2)²
2. **Total SV (MV Inflow)**: Total SV = MV Area × MV VTI (total LV stroke volume)
3. **LVOT Area**: Area = π × (d_LVOT / 2)²
4. **Forward SV (LVOT)**: Forward SV = LVOT Area × LVOT VTI (net antegrade flow)
5. **Regurgitant Volume**: RV = Total SV (MV) − Forward SV (LVOT)
6. **Regurgitant Fraction**: RF = (RV / Total SV) × 100%

### Comparison: Teichholz Method
1. **LV End-Diastolic Volume (Teichholz)**: LVEDV = 7 / (2.4 + LVEDD) × LVEDD³ (LVEDD in cm)
2. **LV End-Systolic Volume (Teichholz)**: LVESV = 7 / (2.4 + LVESD) × LVESD³ (LVESD in cm)
3. **Total LV Stroke Volume**: Total SV = LVEDV − LVESV
4. **LVEF**: LVEF = (Total SV / LVEDV) × 100%
5. **Regurgitant Volume**: RV = Total SV − Forward SV (LVOT)
6. **Regurgitant Fraction**: RF = (RV / Total SV) × 100%

### Severity Classification (ASE Guidelines)
- Mild: RV < 30 mL, RF < 30%
- Moderate: RV 30–59 mL, RF 30–49%
- Severe: RV ≥ 60 mL, RF ≥ 50%

## Interpretation
- **Regurgitant Volume ≥ 60 mL/beat** and **Regurgitant Fraction ≥ 50%** indicate severe AR
- **LVOT-MV method assumes NO significant mitral regurgitation**. If concomitant MR is present, the comparison is invalid; use Simpson's biplane or Teichholz instead.
- **Teichholz Limitation**: Assumes normal LV geometry and significantly underestimates volumes in dilated ventricles with regional wall motion abnormalities or depressed EF. If Teichholz Total SV < LVOT SV, the method is invalid.
- Cross-validate with PISA-derived EROA (≥0.30 cm² = severe) and vena contracta width
- Severe AR with hemodynamic compromise warrants urgent surgical intervention

## References
- Zoghbi WA, et al. Recommendations for Noninvasive Evaluation of Prosthetic Valves. JACC 2019.
- Lancellotti P, et al. Recommendations for the Echocardiographic Assessment of Native Valvular Regurgitation. Eur Heart J Cardiovasc Imaging 2013.
- Teichholz LE, et al. Problems in echocardiographic volume determinations. Am J Cardiol 1976;37:7-11.
- American Society of Echocardiography (ASE) Guidelines for Valvular Regurgitation Quantification

## How to Run
bash
python AR\ Quantification\ Volumetric/scripts/main.py --patient_id <PATIENT_ID>
