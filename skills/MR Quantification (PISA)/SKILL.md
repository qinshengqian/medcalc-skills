---
name: MR Quantification (PISA)
description: Quantifies mitral regurgitation severity using the Proximal Isovelocity Surface Area (PISA) method to calculate Effective Regurgitant Orifice Area (EROA) and Regurgitant Volume.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
  - name: pisa_radius
    type: float
    description: Proximal flow convergence radius in cm
  - name: aliasing_velocity
    type: float
    description: Aliasing velocity (Nyquist limit) in cm/s
  - name: mr_peak_velocity
    type: float
    description: Mitral regurgitation jet peak velocity in m/s
  - name: mr_vti
    type: float
    description: Mitral regurgitation jet velocity-time integral in cm
outputs:
  - name: pisa_area
    type: float
    description: Proximal Isovelocity Surface Area in cm²
  - name: regurgitant_flow
    type: float
    description: Instantaneous regurgitant flow in cm³/s (mL/s)
  - name: eroa
    type: float
    description: Effective Regurgitant Orifice Area in cm²
  - name: regurgitant_volume
    type: float
    description: Regurgitant volume per beat in mL
  - name: mr_severity
    type: string
    description: Severity classification of mitral regurgitation
---

# MR Quantification (PISA)

## Description
The Proximal Isovelocity Surface Area (PISA) method quantifies mitral regurgitation (MR) severity by analyzing the flow convergence zone proximal to the regurgitant orifice. As blood accelerates toward the regurgitant orifice, it forms hemispheric shells of isovelocity, which can be visualized and measured using color Doppler echocardiography.

## Clinical Use Case
This calculator is used when echocardiography reveals mitral regurgitation and the clinician needs to determine whether the MR is mild, moderate, or severe. It is particularly important when surgical decisions (e.g., concurrent MV repair at time of AVR) depend on accurate MR quantification. The PISA method is recommended by ASE/EACVI guidelines as a quantitative approach to MR assessment.

## Calculation Steps
1. **PISA Area**: Calculate the surface area of the hemispheric shell:
   - PISA = 2 × π × r² (where r = proximal flow convergence radius in cm)

2. **Regurgitant Flow**: Multiply PISA area by the aliasing velocity:
   - Q = PISA × Va (where Va = aliasing velocity in cm/s)
   - Result in cm³/s (equivalent to mL/s)

3. **Effective Regurgitant Orifice Area (EROA)**: Divide regurgitant flow by the MR peak velocity:
   - EROA = Q / V_MR (where V_MR is the MR peak velocity in cm/s)
   - Note: Convert m/s to cm/s before calculation

4. **Regurgitant Volume**: Multiply EROA by the MR VTI:
   - RV = EROA × VTI_MR (where VTI_MR is the MR velocity-time integral in cm)

## Interpretation
| Parameter | Mild | Moderate | Severe |
|-----------|------|----------|--------|
| EROA (cm²) | <0.20 | 0.20–0.39 | ≥0.40 |
| Regurgitant Volume (mL/beat) | <30 | 30–44 | ≥45 |

- **Severe MR**: EROA ≥ 0.40 cm² and/or Regurgitant Volume ≥ 60 mL/beat (for primary MR)
- **Severe functional MR**: EROA ≥ 0.20 cm² and/or Regurgitant Volume ≥ 30 mL/beat

## Assumptions and Limitations
- Assumes a hemispheric flow convergence geometry (may over/underestimate if geometry is different)
- Angle correction may be needed if the flow convergence is not truly hemispheric
- Accurate measurement of the PISA radius is critical; small errors are magnified (radius is squared)
- The aliasing velocity setting affects the PISA radius measurement

## How to Run
bash
python MR\ Quantification\ \(PISA\)/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Zoghbi WA, et al. Recommendations for Noninvasive Evaluation of Proximal Isovelocity Surface Area. JASE 2017.
2. Lancellotti P, et al. Recommendations for the Echocardiographic Assessment of Native Valvular Regurgitation. EACVI/ASE Guidelines 2013.
3. Pu M, et al. Quantification of Mitral Regurgitation by the Proximal Convergence Method Using Real-Time 3D Color Doppler. JACC 2016.