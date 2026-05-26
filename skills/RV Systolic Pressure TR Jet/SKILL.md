---
name: RV Systolic Pressure (TR Jet)
description: Calculates right ventricular systolic pressure (RVSP) using tricuspid regurgitation jet velocity and estimated right atrial pressure via the modified Bernoulli equation.
inputs:
  - name: tr_velocity
    type: float
    description: Tricuspid regurgitation peak velocity (m/s)
  - name: rap
    type: integer
    description: Estimated right atrial pressure (mmHg)
outputs:
  - name: rvsp
    type: float
    description: Right ventricular systolic pressure (mmHg)
---

# RV Systolic Pressure (TR Jet)

## Description
Calculates right ventricular systolic pressure (RVSP) non-invasively using echocardiographic measurements of the tricuspid regurgitation (TR) jet velocity and an estimated right atrial pressure (RAP). This is the standard method for estimating pulmonary artery systolic pressure (PASP) in the absence of pulmonary stenosis.

## Clinical Use Case
Used in the echocardiographic assessment of pulmonary hypertension. RVSP estimation is critical for:
- Screening and grading pulmonary hypertension severity
- Surgical timing and perioperative planning in valvular heart disease
- Monitoring disease progression in cardiopulmonary conditions
- Evaluating secondary pulmonary hypertension in left-sided valvular disease

## Calculation Steps
1. Obtain the peak tricuspid regurgitation jet velocity (V_TR) from continuous-wave Doppler
2. Estimate right atrial pressure (RAP) from IVC size and respiratory variation, or use a standard estimate
3. Apply the modified Bernoulli equation to calculate the TR pressure gradient:
   - TR gradient = 4 × (V_TR)²
4. Add RAP to the TR gradient to obtain RVSP:
   - **RVSP = 4 × (V_TR)² + RAP**

**Note:** In the absence of pulmonary stenosis, RVSP ≈ PASP (pulmonary artery systolic pressure). If pulmonary stenosis is present, subtract the transpulmonary gradient.

## Interpretation
| RVSP (mmHg) | Category |
|---|---|
| ≤ 35 | Normal |
| 36–50 | Mild pulmonary hypertension |
| 51–65 | Moderate pulmonary hypertension |
| > 65 | Severe pulmonary hypertension |

These cutoffs are approximate and must be interpreted in clinical context, including symptoms, right heart size/function, and underlying etiology.

## References
- Rudski LG, et al. Guidelines for the Echocardiographic Assessment of the Right Heart in Adults. JASE 2010;23:685-713.
- Galie N, et al. ESC/ERS Guidelines for the Diagnosis and Treatment of Pulmonary Hypertension. Eur Heart J 2015.

## How to Run
bash
python "RV Systolic Pressure TR Jet/scripts/main.py" --patient_id <PATIENT_ID>
