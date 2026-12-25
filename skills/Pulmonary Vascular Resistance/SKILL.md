---
name: Pulmonary Vascular Resistance
description: Calculates Pulmonary Vascular Resistance (PVR) from right heart catheterization data (mPAP, PCWP, CO) to classify pulmonary hypertension as isolated postcapillary vs combined postcapillary and precapillary, guiding decisions on pulmonary vasodilator therapy and left-sided unloading strategy.
inputs:
  - name: mPAP
    type: float
    description: Mean pulmonary artery pressure in mmHg
  - name: PCWP
    type: float
    description: Pulmonary capillary wedge pressure in mmHg
  - name: cardiac_output
    type: float
    description: Cardiac output in L/min
outputs:
  - name: PVR_WU
    type: float
    description: Pulmonary vascular resistance in Wood units
  - name: PVR_dynes
    type: float
    description: Pulmonary vascular resistance in dynes·sec·cm⁻⁵
  - name: TPG
    type: float
    description: Transpulmonary gradient (mPAP - PCWP) in mmHg
  - name: PH_classification
    type: string
    description: Classification of pulmonary hypertension (IpcPH vs CpcPH)
  - name: interpretation
    type: string
    description: Clinical interpretation of PVR results
---

# Pulmonary Vascular Resistance (PVR)

## Description
Calculates Pulmonary Vascular Resistance (PVR) from right heart catheterization hemodynamic data. PVR quantifies the resistance to blood flow through the pulmonary vasculature and is essential for classifying pulmonary hypertension as isolated postcapillary (IpcPH) versus combined postcapillary and precapillary (CpcPH). This distinction has critical therapeutic implications: IpcPH responds to left-sided unloading (diuresis, afterload reduction), while CpcPH may require additional consideration of pulmonary vasodilators and carries a worse prognosis.

## Clinical Use Case
Used when evaluating patients with elevated pulmonary artery pressures and left-sided heart failure to:
- Determine whether pulmonary hypertension is purely passive (postcapillary) or has a reactive/fixed (precapillary) component
- Guide decisions on pulmonary vasodilator therapy versus left-sided unloading
- Assess prognosis: CpcPH carries higher mortality than IpcPH
- Monitor response to decongestion therapy: if PVR decreases with PCWP reduction, the component is passive; if PVR remains elevated, there is fixed vascular remodeling
- Evaluate candidacy for advanced heart failure therapies (LVAD, transplant)

## Calculation Steps
1. Retrieve right heart catheterization data from EHR: mPAP, PCWP, cardiac output
2. Calculate transpulmonary gradient: TPG = mPAP - PCWP
3. Calculate PVR in Wood units: PVR = (mPAP - PCWP) / CO
4. Convert to dynes·sec·cm⁻⁵: PVR_dynes = PVR_WU × 80
5. Classify pulmonary hypertension subtype:
   - If PCWP > 15 mmHg:
     - IpcPH: PVR ≤ 3 WU (and DPG < 7 mmHg if dPAP available)
     - CpcPH: PVR > 3 WU (and/or DPG ≥ 7 mmHg)
   - If PCWP ≤ 15 mmHg: Precapillary PH (Group 1, 3, 4, or 5)
6. Provide clinical interpretation based on PVR values and classification

## Interpretation
- PVR < 3 WU (< 240 dynes·sec·cm⁻⁵): Normal pulmonary vascular resistance or isolated postcapillary PH
  - Pulmonary hypertension is purely passive from elevated left-sided filling pressures
  - Aggressive decongestion and afterload reduction should improve pulmonary pressures
- PVR 3-5 WU (240-400 dynes·sec·cm⁻⁵): Mildly elevated PVR — combined postcapillary and precapillary PH
  - Suggests reactive pulmonary vasoconstriction or early vascular remodeling beyond passive congestion
  - May partially respond to left-sided unloading; consider pulmonary vasodilators if persistent
- PVR > 5 WU (> 400 dynes·sec·cm⁻⁵): Significantly elevated PVR — advanced combined PH
  - Significant fixed or reactive pulmonary vascular disease
  - Less likely to respond to left-sided unloading alone
  - Consider pulmonary vasodilators; evaluate for RV failure
  - May affect candidacy for LVAD or heart transplant

### Transpulmonary Gradient (TPG)
- TPG ≤ 12 mmHg: Suggests passive congestion (IpcPH)
- TPG > 12 mmHg: Suggests additional precapillary component (CpcPH)

### PH Classification (ESC/ERS 2022 Guidelines)
- Isolated Postcapillary PH (IpcPH): PCWP > 15, PVR ≤ 3 WU
- Combined Postcapillary and Precapillary PH (CpcPH): PCWP > 15, PVR > 3 WU

## References
- Vachiéry JL, et al. ESC/ERS Guidelines for the diagnosis and treatment of pulmonary hypertension. Eur Heart J. 2022;43(38):3618-3731.
- Galiè N, et al. 2015 ESC/ERS Guidelines for diagnosis and treatment of pulmonary hypertension. Eur Heart J. 2015;36(44):3113-3178.
- Naeije R, Vachiéry JL. Pulmonary hypertension in heart failure: a guide to management. Eur Heart J. 2021.
- Miller WL, et al. Pulmonary vascular resistance in heart failure: clinical implications. JACC Heart Fail. 2020.

## How to Run

python Pulmonary\ Vascular\ Resistance/scripts/main.py --patient_id <PATIENT_ID>