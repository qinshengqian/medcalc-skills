---
name: Modified Bernoulli Equation
description: Calculates transvalvular pressure gradients (peak and mean aortic, TR gradient, PASP) from Doppler velocities using the Modified Bernoulli equation (ΔP = 4v²).
inputs:
  - name: peak_av_velocity
    type: float
    description: Peak aortic jet velocity (v₂) in m/s (from CW Doppler)
  - name: pre_stenotic_velocity
    type: float
    description: Pre-stenotic / LVOT velocity (v₁) in m/s; if available, extended formula ΔP = 4(v₂² − v₁²) is used
  - name: mean_velocity
    type: float
    description: Mean transvalvular jet velocity in m/s (from CW Doppler); if available, mean gradient is computed directly via ΔP = 4v²
  - name: av_vti
    type: float
    description: Aortic valve velocity-time integral in cm (from CW Doppler)
  - name: tr_velocity
    type: float
    description: Tricuspid regurgitation jet velocity in m/s (from CW Doppler)
  - name: estimated_rap
    type: float
    description: Estimated right atrial pressure in mmHg (default 10)
outputs:
  - name: peak_av_gradient_mmhg
    type: float
    description: Peak instantaneous transvalvular pressure gradient in mmHg
  - name: mean_av_gradient_mmhg
    type: float
    description: Estimated mean transvalvular pressure gradient in mmHg
  - name: tr_gradient_mmhg
    type: float
    description: TR jet gradient (RV-RA) in mmHg
  - name: estimated_pasp_mmhg
    type: float
    description: Estimated pulmonary artery systolic pressure in mmHg
---

# Modified Bernoulli Equation

## Description
The Modified Bernoulli Equation is a simplified hemodynamic formula used in echocardiography to estimate transvalvular pressure gradients from measured blood flow velocities. It is derived from the Bernoulli principle, which relates fluid flow velocity to pressure.

The full Bernoulli equation accounts for convective acceleration, flow acceleration, and viscous friction. The modified (simplified) version makes the following assumptions:
- The proximal velocity (v₁) is much smaller than the distal velocity (v₂), so v₁² is negligible
- Flow acceleration and viscous friction terms are negligible

This simplifies to: **ΔP = 4v²**

where:
- ΔP = instantaneous transvalvular pressure gradient (mmHg)
- v = velocity across the valve (m/s)
- The constant 4 arises from the conversion factor (½ × ρ, where ρ = blood density ≈ 1.06 g/cm³, and unit conversions from dyne/cm² to mmHg)

### Gradient Types Calculated
1. **Peak Aortic Gradient**: ΔP_peak = 4 × Vmax² (from peak aortic jet velocity)
2. **Mean Aortic Gradient**: Estimated from VTI-based parabolic envelope model: Mean ΔP = (32/15) × Vmax², or empirical ratio (~0.64 × peak)
3. **TR Gradient**: ΔP_TR = 4 × V_TR² (for RV-RA pressure estimation)
4. **Estimated PASP**: TR gradient + estimated RAP

## Clinical Use Case
This calculator is essential for:
- Quantifying the severity of valvular stenosis (aortic stenosis, mitral stenosis, etc.)
- Classifying aortic stenosis severity (mild, moderate, severe) based on peak and mean gradient thresholds
- Evaluating low-flow, low-gradient aortic stenosis scenarios where gradient interpretation is nuanced
- Estimating pulmonary artery systolic pressure from TR jet velocity
- Guiding decisions about valve intervention or replacement

## Calculation Steps
### Peak Aortic Gradient
1. Obtain the peak transvalvular jet velocity (v₂) from continuous-wave Doppler
2. If pre-stenotic velocity (v₁) is available and > 0, use the **extended Modified Bernoulli**:
   - ΔP_peak = 4 × (v₂² − v₁²)
   - This accounts for the kinetic energy of blood proximal to the stenosis
3. If v₁ is negligible or unavailable, use the **simplified Modified Bernoulli**:
   - ΔP_peak = 4 × v₂²

### Mean Aortic Gradient Estimation
- Using parabolic envelope model: Mean ΔP = (32/15) × Vmax²
- Using empirical approximation: Mean ΔP ≈ 0.64 × Peak ΔP
- Both methods assume a roughly parabolic velocity-time curve characteristic of aortic stenosis

### TR Gradient and PASP
1. Apply Modified Bernoulli to TR velocity: ΔP_TR = 4 × V_TR²
2. Add estimated RAP: PASP ≈ ΔP_TR + RAP

## Interpretation
For aortic stenosis peak instantaneous gradients:
- Mild: < 20-25 mmHg (v < 2.5-3.0 m/s)
- Moderate: 25-40 mmHg (v 3.0-4.0 m/s)
- Severe: > 40 mmHg (v > 4.0 m/s)

For aortic stenosis mean gradients:
- Mild: < 10-15 mmHg
- Moderate: 15-25 mmHg  
- Severe: ≥ 40 mmHg

Pulmonary hypertension indicators:
- TR gradient > 35-40 mmHg suggests elevated PASP
- PASP > 35-40 mmHg at rest suggests pulmonary hypertension

Note: In low-flow states, severe AS may present with lower gradients despite a small valve area (paradoxical low-flow severe AS with preserved EF, or classical low-flow severe AS with reduced EF). Dobutamine stress echo or CT calcium scoring may be needed for further characterization.

## How to Run
bash
python "Modified Bernoulli Equation/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Hatle L, Angelsen B. Doppler Ultrasound in Cardiology. 2nd ed. Philadelphia: Lea & Febiger; 1985.
- Baumgartner H, et al. 2017 ESC/EACTS Guidelines for the management of valvular heart disease. Eur Heart J. 2017;38(36):2739-2791.
- Otto CM, et al. 2020 ACC/AHA Guideline for the Management of Patients With Valvular Heart Disease. J Am Coll Cardiol. 2021;77(4):e25-e197.