---
name: PCWP (Echo)
description: Estimate Pulmonary Capillary Wedge Pressure (PCWP) from echocardiographic diastolic parameters using the E/e' ratio (Nagueh formula).
inputs:
  - name: e_velocity
    type: float
    description: Mitral inflow early diastolic velocity (E) in cm/s
  - name: e_prime_lateral
    type: float
    description: Lateral mitral annular early diastolic velocity (e') in cm/s
outputs:
  - name: e_e_prime_ratio
    type: float
    description: E/e' ratio
  - name: pcwp
    type: float
    description: Estimated pulmonary capillary wedge pressure in mmHg
---

# PCWP (Echo)

## Description
Estimates left-sided filling pressures (pulmonary capillary wedge pressure, PCWP) from echocardiographic tissue Doppler parameters using the E/e' ratio. Elevated PCWP indicates postcapillary pulmonary hypertension, typically from left-sided valvular or myocardial disease.

## Clinical Use Case
Used when evaluating a patient with pulmonary hypertension to determine whether it is postcapillary (driven by left heart disease) versus precapillary (primary pulmonary vascular disease). This distinction is critical in valvular heart disease decision-making, especially when considering concomitant mitral valve surgery with aortic valve replacement.

## Calculation Steps
1. Calculate the E/e' ratio: E/e' = E velocity (cm/s) / e' velocity (cm/s)
2. Apply the Nagueh formula using lateral e':
   PCWP (mmHg) = 1.24 × (E/e') + 1.9

## Interpretation
- PCWP ≤ 15 mmHg: Normal left-sided filling pressures
- PCWP 16–25 mmHg: Moderately elevated (postcapillary component likely)
- PCWP > 25 mmHg: Markedly elevated (significant postcapillary pulmonary hypertension)
- E/e' ratio < 8: Normal filling pressures
- E/e' ratio 8–15: Grey zone
- E/e' ratio > 15: Elevated filling pressures

## References
- Nagueh SF, et al. Doppler tissue imaging: a noninvasive technique for evaluation of left ventricular relaxation and estimation of filling pressures. J Am Coll Cardiol. 1997;30(6):1527-1533.
- Ommen SR, et al. Clinical utility of Doppler echocardiography and tissue Doppler imaging in the estimation of left ventricular filling pressures. Circulation. 2000;102(15):1788-1794.

## How to Run
bash
python PCWP\ (Echo)/scripts/main.py --patient_id <PATIENT_ID>
