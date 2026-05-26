---
name: Fractional Excretion of Urea (FEUrea)
description: Calculates FEUrea to differentiate prerenal from intrinsic acute kidney injury, especially in patients on diuretics.
inputs:
  - name: serum_bun
    type: float
    description: Blood Urea Nitrogen in mg/dL
  - name: serum_creatinine
    type: float
    description: Serum creatinine in mg/dL
  - name: urine_urea
    type: float
    description: Urine urea nitrogen in mg/dL
  - name: urine_creatinine
    type: float
    description: Urine creatinine in mg/dL
outputs:
  - name: feurea
    type: float
    description: Fractional Excretion of Urea as a percentage
---

# Fractional Excretion of Urea (FEUrea)

## Description
The Fractional Excretion of Urea (FEUrea) calculates the percentage of filtered urea that is excreted in the urine. It is used to differentiate prerenal azotemia from intrinsic acute kidney injury (AKI). Unlike the Fractional Excretion of Sodium (FENa), FEUrea remains reliable in patients receiving diuretics, since urea reabsorption in the proximal tubule is not significantly affected by diuretics.

## Clinical Use Case
FEUrea is most useful in patients with acute kidney injury who are receiving diuretics, where FENa may be falsely elevated and therefore unreliable. It helps distinguish whether the AKI is due to inadequate renal perfusion (prerenal) or intrinsic renal damage (e.g., acute tubular necrosis).

## Calculation Steps
1. Obtain simultaneous serum and urine samples for urea (BUN) and creatinine.
2. Apply the formula:
   
   FEUrea (%) = (Urine Urea / Serum BUN) / (Urine Creatinine / Serum Creatinine) × 100

3. All values should be in consistent units (mg/dL).

## Interpretation
- **FEUrea < 35%**: Suggests prerenal azotemia — the kidneys are retaining urea in an effort to maintain intravascular volume.
- **FEUrea ≥ 35%**: Suggests intrinsic renal injury (e.g., acute tubular necrosis) — the damaged tubules cannot appropriately reabsorb urea.

### Important Caveats
- FEUrea is preferred over FENa in patients on diuretics.
- In early prerenal AKI, FEUrea may be very low (<20%), reflecting avid urea reabsorption.
- A value in the borderline range (30-35%) should be interpreted in clinical context.

## References
- Kaplan AA, Kohn OF. Fractional excretion of urea as a guide to renal dysfunction. Am J Nephrol. 1992;12(1-2):49-54.
- Carvounis CP, Nisar S, Guro-Razuman S. Significance of the fractional excretion of urea in the differential diagnosis of acute renal failure. Kidney Int. 2002;62(6):2223-2229.

## How to Run
bash
python "Fractional Excretion of Urea (FEUrea)/scripts/main.py" --patient_id <PATIENT_ID>
