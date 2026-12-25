---
name: MR Quantification (Volumetric)
description: Quantifies mitral regurgitation severity using the volumetric method by comparing total LV stroke volume (Teichholz from LVEDD/LVESD) against forward stroke volume (LVOT Area × VTI), yielding regurgitant volume, regurgitant fraction, and severity classification.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for echocardiographic measurements and vital signs.
outputs:
  - name: total_sv
    type: float
    description: Total LV stroke volume (Teichholz) in mL/beat
  - name: forward_sv
    type: float
    description: Forward stroke volume (LVOT) in mL/beat
  - name: regurgitant_volume
    type: float
    description: Regurgitant volume in mL/beat
  - name: regurgitant_fraction
    type: float
    description: Regurgitant fraction as a percentage
  - name: severity
    type: string
    description: MR severity classification (Mild/Moderate/Severe)
---

# MR Quantification (Volumetric)

## Description
The volumetric method quantifies mitral regurgitation (MR) severity by comparing total LV stroke volume against forward (antegrade) stroke volume. The total LV stroke volume is derived from LV dimensions using the Teichholz formula, while forward stroke volume is calculated from LVOT measurements. The difference represents the regurgitant volume.

**Method**: Total SV (Teichholz) − Forward SV (LVOT) = Regurgitant Volume

This is particularly useful as a cross-check for the PISA method, especially with eccentric MR jets where the flow convergence geometry may not be hemispheric.

## Clinical Use Case
This calculator is used when echocardiographic LV dimensions (LVIDd, LVIDs) and LVOT measurements (diameter, VTI) are available to independently quantify MR severity. It is especially valuable for:
- Cross-validating PISA-derived EROA and regurgitant volume
- Eccentric MR jets where PISA assumptions may not hold
- Flail leaflet scenarios where multiple quantification methods should agree
- Surgical decision-making in acute severe MR

## Calculation Steps

### Step 1: Total LV Stroke Volume (Teichholz Method)
1. **LV End-Diastolic Volume (LVEDV)**: LVEDV = 7 / (2.4 + LVIDd) × LVIDd³ (LVIDd in cm)
2. **LV End-Systolic Volume (LVESV)**: LVESV = 7 / (2.4 + LVIDs) × LVIDs³ (LVIDs in cm)
3. **Total SV**: Total SV = LVEDV − LVESV
4. **LVEF**: LVEF = (Total SV / LVEDV) × 100%

### Step 2: Forward Stroke Volume (LVOT Method)
1. **LVOT Area**: Area = π × (d_LVOT / 2)²
2. **Forward SV**: Forward SV = LVOT Area × LVOT VTI

### Step 3: Regurgitant Quantification
1. **Regurgitant Volume**: RV = Total SV − Forward SV
2. **Regurgitant Fraction**: RF = (RV / Total SV) × 100%

### Severity Classification (ASE Guidelines for MR)
- Mild: RV < 30 mL, RF < 30%
- Moderate: RV 30–44 mL, RF 30–39%
- Severe: RV ≥ 60 mL, RF ≥ 50%
- Moderate-to-Severe (borderline): RV 45–59 mL, RF 40–49%

## Interpretation
- **Regurgitant Volume ≥ 60 mL/beat** and **Regurgitant Fraction ≥ 50%** indicate severe MR
- **Teichholz Limitation**: Assumes normal LV geometry and significantly underestimates volumes in dilated ventricles, regional wall motion abnormalities, or depressed EF. If Teichholz Total SV < LVOT Forward SV, the method is invalid.
- **Eccentric Jet Consideration**: With eccentric MR (e.g., flail leaflet), the volumetric method may underestimate true regurgitant volume compared to PISA or proximal isovelocity methods because Teichholz does not capture the full volumetric load from the regurgitant chamber.
- Cross-validate with PISA-derived EROA (≥0.40 cm² = severe MR) and vena contracta width
- Severe MR with flail leaflet and hemodynamic compromise warrants urgent surgical intervention

## References
- Zoghbi WA, et al. Recommendations for Noninvasive Evaluation of Native Valvular Regurgitation. JACC 2017.
- Lancellotti P, et al. Recommendations for the Echocardiographic Assessment of Native Valvular Regurgitation. Eur Heart J Cardiovasc Imaging 2013.
- Teichholz LE, et al. Problems in echocardiographic volume determinations. Am J Cardiol 1976;37:7-11.
- American Society of Echocardiography (ASE) Guidelines for Valvular Regurgitation Quantification

## How to Run
bash
python MR\ Quantification\ (Volumetric)/scripts/main.py --patient_id <PATIENT_ID>
