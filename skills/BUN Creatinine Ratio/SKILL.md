---
name: BUN Creatinine Ratio
description: Calculates the BUN/Creatinine ratio to help distinguish prerenal azotemia from intrinsic renal injury in acute kidney injury.
inputs:
  - name: BUN
    type: float
    description: Blood Urea Nitrogen in mg/dL
  - name: Creatinine
    type: float
    description: Serum Creatinine in mg/dL
outputs:
  - name: bun_creatinine_ratio
    type: float
    description: The BUN/Creatinine ratio
  - name: interpretation
    type: string
    description: Clinical interpretation of the ratio
---

# BUN Creatinine Ratio

## Description
The BUN/Creatinine ratio is a simple calculation used to help differentiate the cause of acute kidney injury (AKI). By comparing the relationship between blood urea nitrogen (BUN) and serum creatinine, clinicians can gain insight into whether kidney dysfunction is likely prerenal (volume-responsive) or due to intrinsic renal damage.

## Clinical Use Case
This calculator is used when evaluating a patient with acute kidney injury to help determine:
- Whether the AKI is likely prerenal (volume-responsive) vs. intrinsic (e.g., acute tubular necrosis)
- Whether aggressive fluid resuscitation may be beneficial
- The urgency of nephrology consultation

## Calculation Steps
1. Obtain the most recent BUN value (mg/dL) from laboratory results
2. Obtain the most recent serum creatinine value (mg/dL) from laboratory results
3. Calculate: BUN/Creatinine Ratio = BUN (mg/dL) ÷ Creatinine (mg/dL)

## Interpretation
| Ratio | Interpretation | Common Causes |
|-------|---------------|---------------|
| > 20:1 | Prerenal azotemia | Volume depletion, decreased renal perfusion, GI bleeding, high protein intake, catabolic state |
| 10-20:1 | Normal range / Intrinsic renal disease | Acute tubular necrosis (ATN), interstitial nephritis, glomerulonephritis |
| < 10:1 | Low ratio | Liver disease, malnutrition, overhydration, rhabdomyolysis |

### Key Clinical Points
- A ratio > 20:1 strongly suggests a **prerenal** process where the kidneys are still able to concentrate urea but creatinine clearance is reduced due to decreased perfusion.
- A ratio between 10-20:1 is less specific and may be seen in intrinsic renal disease where both BUN and creatinine rise proportionally.
- A ratio < 10:1 should raise concern for conditions like liver disease (decreased urea production) or rhabdomyolysis (disproportionate creatinine rise from muscle breakdown).
- This ratio should always be interpreted in the clinical context, including volume status, medication history, and other lab findings.

## How to Run
bash
python "BUN Creatinine Ratio/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Rose BD, Post TW. Clinical Physiology of Acid-Base and Electrolyte Disorders. 5th ed. McGraw-Hill; 2001.
- Waikar SS, Bonventre JV. Creatinine kinetics and the definition of acute kidney injury. J Am Soc Nephrol. 2009;20(3):672-679.
- KDIGO Clinical Practice Guideline for Acute Kidney Injury. Kidney Int Suppl. 2012;2(1):1-138.