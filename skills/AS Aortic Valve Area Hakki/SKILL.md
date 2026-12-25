---
name: AS: Aortic Valve Area (Hakki)
description: Calculates aortic valve area using the Hakki simplified equation (AVA = CO / sqrt(gradient)), a bedside simplification of the Gorlin formula using peak-to-peak or mean transvalvular gradient.
inputs:
  - name: cardiac_output
    type: float
    description: Cardiac output in L/min (from Fick or thermodilution)
  - name: gradient
    type: float
    description: Transvalvular gradient in mmHg (preferably peak-to-peak from catheterization; mean gradient as fallback)
outputs:
  - name: aortic_valve_area
    type: float
    description: Aortic valve area in cm²
  - name: severity
    type: string
    description: Severity classification (mild/moderate/severe/very severe)
---

# AS: Aortic Valve Area (Hakki)

## Description
The Hakki equation is a simplified version of the Gorlin formula for calculating aortic valve area (AVA) in patients with aortic stenosis. It removes the heart rate and systolic ejection period terms, providing a quick bedside estimate. The original Hakki equation uses peak-to-peak gradient from cardiac catheterization; if only mean gradient is available, it can be used as a substitute.

## Clinical Use Case
Used as a rapid cross-check or bedside alternative to the full Gorlin formula when cardiac output and transvalvular gradient are known. Particularly useful for confirming severity of aortic stenosis when Gorlin and Hakki estimates converge. In low-flow/low-gradient AS, comparing the Hakki-derived AVA with continuity equation AVA helps determine whether the small valve area is real or flow-dependent.

## Calculation Steps
1. Obtain cardiac output (CO) in L/min from Fick method or thermodilution.
2. Obtain transvalvular gradient in mmHg — preferably peak-to-peak gradient from cardiac catheterization (original Hakki); mean gradient from Doppler echo can be used as a fallback.
3. Apply the Hakki equation:
   **AVA = CO / √(ΔP)**
   where ΔP is the peak-to-peak gradient (or mean gradient if P-P not available).
4. Classify severity:
   - Mild: AVA > 1.5 cm²
   - Moderate: AVA 1.0–1.5 cm²
   - Severe: AVA < 1.0 cm²
   - Very severe: AVA < 0.7 cm²

## Interpretation
- An AVA < 1.0 cm² indicates severe aortic stenosis.
- If Hakki and Gorlin estimates agree in the severe range, confidence in the diagnosis is high.
- Discrepancy between Hakki/Gorlin and continuity equation AVA may indicate flow-dependent effects on the Gorlin-type formulas — in low-flow states, Gorlin-derived AVAs tend to be smaller than continuity equation AVAs.
- Both methods confirming severe AS (even with different absolute values) strongly supports the diagnosis.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Hakki AH et al. A simplified valve formula for the calculation of stenotic cardiac valve areas. Circulation. 1981;63(5):1050-1055.