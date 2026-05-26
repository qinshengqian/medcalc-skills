---
name: Systemic Vascular Resistance
description: Calculates Systemic Vascular Resistance (SVR) from hemodynamic catheterization data (MAP, CVP, CO) to classify shock etiology and guide vasopressor and inotropic therapy.
inputs:
  - name: MAP
    type: float
    description: Mean arterial pressure in mmHg
  - name: CVP
    type: float
    description: Central venous pressure (right atrial pressure) in mmHg
  - name: cardiac_output
    type: float
    description: Cardiac output in L/min
outputs:
  - name: SVR_WU
    type: float
    description: Systemic vascular resistance in Wood units
  - name: SVR_dynes
    type: float
    description: Systemic vascular resistance in dynes·sec·cm⁻⁵
  - name: perfusion_gradient
    type: float
    description: MAP minus CVP (driving pressure for systemic flow) in mmHg
  - name: svr_classification
    type: string
    description: Classification of SVR as low, normal, or elevated
  - name: interpretation
    type: string
    description: Clinical interpretation of SVR results
---

# Systemic Vascular Resistance (SVR)

## Description
Calculates Systemic Vascular Resistance (SVR) from invasive hemodynamic data obtained via arterial line and PA catheter. SVR quantifies the resistance to blood flow through the systemic vasculature and is essential for distinguishing cardiogenic shock (elevated SVR) from distributive/vasodilatory shock (low SVR). This distinction has critical therapeutic implications: cardiogenic shock requires inotropes and/or mechanical circulatory support, while vasodilatory shock requires vasopressors.

## Clinical Use Case
Used when evaluating patients with hypotension and shock to:
- Differentiate cardiogenic shock (high SVR) from distributive shock (low SVR)
- Guide vasopressor selection and titration
- Assess adequacy of compensatory vasoconstriction
- Monitor response to inotropic and vasopressor therapy
- Evaluate perfusion pressure gradient (MAP - CVP) for organ perfusion adequacy
- Inform decisions on mechanical circulatory support

## Calculation Steps
1. Retrieve invasive hemodynamic data from EHR: MAP, CVP (right atrial pressure), cardiac output
2. Calculate the perfusion gradient (driving pressure): Gradient = MAP - CVP
3. Calculate SVR in Wood units: SVR = (MAP - CVP) / CO
4. Convert to dynes·sec·cm⁻⁵: SVR_dynes = SVR_WU × 80
5. Classify SVR:
   - Low: < 800 dynes·sec·cm⁻⁵ (< 10 WU) — suggests vasodilatory/distributive process
   - Normal: 800-1200 dynes·sec·cm⁻⁵ (10-15 WU)
   - Elevated: > 1200 dynes·sec·cm⁻⁵ (> 15 WU) — suggests compensatory vasoconstriction from low output
6. Provide clinical interpretation based on SVR values and shock context

## Interpretation
- SVR < 800 dynes·sec·cm⁻⁵ (< 10 WU): Low systemic vascular resistance
  - Suggests vasodilatory/distributive shock (septic, anaphylactic, neurogenic)
  - Primary therapy: vasopressors to restore vascular tone
  - Consider additional causes: adrenal insufficiency, liver failure, vasodilator medications

- SVR 800-1200 dynes·sec·cm⁻⁵ (10-15 WU): Normal systemic vascular resistance
  - Vascular tone is appropriate; hypotension likely from other mechanisms
  - Consider hypovolemia, mixed shock states

- SVR > 1200 dynes·sec·cm⁻⁵ (> 15 WU): Elevated systemic vascular resistance
  - Indicates compensatory vasoconstriction in response to low cardiac output
  - Classic finding in cardiogenic shock
  - Primary therapy: inotropes and/or mechanical circulatory support; avoid excessive vasopressors
  - Very high SVR (> 2000 dynes·sec·cm⁻⁵) suggests severe compensatory vasoconstriction with impending end-organ hypoperfusion

### Perfusion Gradient (MAP - CVP)
- Gradient < 60 mmHg: Inadequate driving pressure for organ perfusion; consider vasopressor support
- Gradient 60-70 mmHg: Borderline perfusion pressure; monitor closely
- Gradient > 70 mmHg: Generally adequate perfusion pressure if cardiac output is sufficient

## References
- Vincent JL, De Backer D. Circulatory shock. N Engl J Med. 2013;369(18):1726-1734.
- Bechstein W, et al. Hemodynamic monitoring in shock. Intensive Care Med. 2021.
- Overgaard CB, Dzavík V. Inotropes and vasopressors: review of physiology and clinical use. Cardiovasc Hematol Disord Drug Targets. 2008;8(3):203-217.
- Society of Critical Care Medicine. Hemodynamic monitoring guidelines. Crit Care Med. 2022.

## How to Run

python Systemic\ Vascular\ Resistance/scripts/main.py --patient_id <PATIENT_ID>