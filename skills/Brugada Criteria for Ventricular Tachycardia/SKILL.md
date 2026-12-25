---
name: Brugada Criteria for Ventricular Tachycardia
description: A stepwise algorithm to differentiate ventricular tachycardia (VT) from supraventricular tachycardia (SVT) with aberrant conduction in wide-complex tachycardias
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query EHR data
outputs:
  - name: step1_result
    type: string
    description: Whether RS complexes are absent in all precordial leads (VT criterion)
  - name: step2_result
    type: string
    description: Whether RS interval > 100ms in any precordial lead (VT criterion)
  - name: step3_result
    type: string
    description: Whether AV dissociation is present (VT criterion)
  - name: step4_result
    type: string
    description: Whether morphology criteria for VT are met in V1/V6
  - name: diagnosis
    type: string
    description: Final rhythm interpretation - VT or SVT with aberrancy
  - name: step_diagnosed
    type: string
    description: The Brugada step at which the diagnosis was made
---

# Brugada Criteria for Ventricular Tachycardia

## Description
The Brugada criteria (also known as the Brugada algorithm) is a stepwise approach to differentiate ventricular tachycardia (VT) from supraventricular tachycardia (SVT) with aberrant conduction in patients presenting with wide-complex tachycardia (WCT). The algorithm proceeds through 4 sequential steps; if any step is positive, VT is diagnosed.

## Clinical Use Case
This calculator is used when a patient presents with a wide-complex tachycardia and the clinician needs to determine whether the rhythm is ventricular tachycardia or SVT with aberrancy. This distinction is critical because management differs significantly — unstable VT requires immediate cardioversion, while SVT with aberrancy may be managed differently.

## Calculation Steps

### Step 1: Absence of RS Complex in Precordial Leads
Examine all precordial leads (V1-V6). If there is NO RS complex (including no R or S wave forming a true RS pattern) in ANY of the precordial leads, the diagnosis is **VT**.
- If positive → **VT** (stop algorithm)
- If negative (at least one RS complex present) → proceed to Step 2

### Step 2: RS Interval > 100 ms
In any precordial lead with an RS complex, measure the interval from the onset of the R wave to the nadir of the S wave. If this interval exceeds 100 ms in ANY precordial lead, the diagnosis is **VT**.
- If positive → **VT** (stop algorithm)
- If negative (RS interval ≤ 100 ms in all precordial leads) → proceed to Step 3

### Step 3: AV Dissociation
Look for evidence of atrioventricular dissociation, fusion beats, or capture beats.
- AV dissociation: P waves and QRS complexes are independent of each other
- Fusion beats: QRS complexes that are a blend of sinus and ventricular morphology
- Capture beats: Narrow QRS complexes occurring at a shorter interval than the wide-complex rhythm
- If any of these are present → **VT** (stop algorithm)
- If absent → proceed to Step 4

### Step 4: Morphology Criteria in V1 and V6
Examine QRS morphology in leads V1 and V6:

**For RBBB-type morphology (dominant R in V1):**
- V1: Monophasic R, QR, or RS pattern → suggests VT
- V6: R/S ratio < 1, QR, or QS pattern → suggests VT

**For LBBB-type morphology (dominant S in V1):**
- V1: R wave duration > 30 ms, notched downslope of S > 60 ms, or delayed S nadir > 60 ms → suggests VT
- V6: QR or QS pattern → suggests VT

If morphology criteria for VT are met → **VT**
If morphology criteria for VT are NOT met → **SVT with aberrancy**

## Interpretation
- If any of Steps 1-3 are positive, or Step 4 morphology criteria are met → **Ventricular Tachycardia**
- If all 4 steps are negative → **SVT with Aberrancy**

The algorithm has high sensitivity (>98%) for detecting VT when applied systematically.

## References
1. Brugada P, Brugada J, Mont L, et al. A new approach to the differential diagnosis of a regular tachycardia with a wide QRS complex. Circulation. 1991;83(5):1649-1659.
2. Brugada P, Brugada J, Mont L, et al. Differential diagnosis of wide QRS complex tachycardia. Cardiol Clin. 1992;10(3):435-450.

## How to Run

python "Brugada Criteria for Ventricular Tachycardia/scripts/main.py" --patient_id <PATIENT_ID>
