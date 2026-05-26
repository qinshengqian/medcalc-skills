---
name: AR: Regurgitant Orifice (PISA)
description: Calculates the Effective Regurgitant Orifice Area (EROA) for aortic regurgitation using the Proximal Isovelocity Surface Area (PISA) method based on TEE/TTE flow convergence data.
inputs:
  - name: pisa_radius
    type: float
    description: Radius of the proximal flow convergence hemisphere in cm
  - name: aliasing_velocity
    type: float
    description: Aliasing velocity (Nyquist limit) in cm/s
  - name: peak_regurgitant_velocity
    type: float
    description: Peak velocity of the aortic regurgitant jet in cm/s
outputs:
  - name: eroa
    type: float
    description: Effective Regurgitant Orifice Area in cm²
  - name: severity
    type: string
    description: Severity classification (Mild, Moderate, Severe)
---

# AR: Regurgitant Orifice (PISA)

## Description
Calculates the Effective Regurgitant Orifice Area (EROA) for aortic regurgitation using the Proximal Isovelocity Surface Area (PISA) method. This method quantifies regurgitation severity by analyzing the flow convergence zone proximal to the regurgitant orifice on color Doppler echocardiography.

## Clinical Use Case
Used when TEE or TTE reports provide proximal flow convergence (PISA) data for aortic regurgitation. This is particularly important when qualitative assessment suggests severe AR, but quantitative confirmation is needed before surgical decision-making. The PISA method is the recommended quantitative approach per ASE/EAE guidelines for valvular regurgitation assessment.

## Calculation Steps
1. Obtain the PISA radius (r) from the color Doppler flow convergence zone (in cm)
2. Obtain the aliasing velocity (Va), which is the Nyquist limit of the color Doppler (in cm/s). If not reported, a standard default of 40 cm/s is used for AR PISA.
3. Obtain the peak regurgitant velocity (Vmax) from continuous-wave Doppler of the AR jet (in cm/s). If not directly reported:
   a. Estimate LVEDP from E/e' ratio using Nagueh formula: LVEDP ≈ 1.24 × (E/e') + 4.6 mmHg
   b. If E/e' unavailable, assume LVEDP ≈ 25 mmHg for severe AR with elevated filling pressures
   c. Estimate peak AR gradient = SBP − LVEDP
   d. Calculate Vmax = √(4 × Peak AR gradient) × 100 (cm/s) via modified Bernoulli
4. If PISA radius is not explicitly reported but a reported EROA is available in the findings, the PISA radius is back-calculated: r = √(EROA × Vmax / (2π × Va))
5. Calculate the flow rate: Flow Rate = 2 × π × r² × Va
6. Calculate EROA: EROA = Flow Rate / Vmax = (2 × π × r² × Va) / Vmax
7. Validate calculated EROA against any reported EROA in the echo findings
8. Assess reliability of PISA method in the context of valve anatomy (vegetations, perforations, abscess)
9. Classify severity based on EROA:
   - Mild: EROA < 0.10 cm²
   - Moderate: EROA 0.10–0.29 cm²
   - Severe: EROA ≥ 0.30 cm²

## Interpretation
- **Mild AR** (EROA < 0.10 cm²): Typically managed conservatively with serial monitoring
- **Moderate AR** (EROA 0.10–0.29 cm²): Close follow-up; surgical intervention if symptomatic or with declining LV function
- **Severe AR** (EROA ≥ 0.30 cm²): Surgical intervention indicated, especially when symptomatic or with LV dysfunction (EF < 50%)

In the context of infective endocarditis with severe AR, urgent surgical intervention is typically warranted.

## How to Run

python "AR: Regurgitant Orifice (PISA)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Zoghbi WA, et al. Recommendations for Noninvasive Evaluation of Prosthetic Valvular Regurgitation. JACC 2011.
- Lancellotti P, et al. European Association of Echocardiography recommendations for the assessment of valvular regurgitation. Eur J Echocardiogr 2010.
- Guidelines for the Evaluation of Valvular Regurgitation: ASE/EAE Guidelines, 2003.