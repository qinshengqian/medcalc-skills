---
name: Fractional Excretion of Sodium (FENa)
description: Determines if renal failure is due to prerenal or intrinsic pathology by calculating the percentage of filtered sodium excreted in urine.
inputs:
  - name: urine_sodium
    type: float
    description: Urine sodium concentration in mEq/L
  - name: urine_creatinine
    type: float
    description: Urine creatinine concentration in mg/dL
  - name: serum_sodium
    type: float
    description: Serum sodium concentration in mEq/L
  - name: serum_creatinine
    type: float
    description: Serum creatinine concentration in mg/dL
outputs:
  - name: FENa
    type: float
    description: Fractional Excretion of Sodium as a percentage
---

# Fractional Excretion of Sodium (FENa)

## Description
Fractional Excretion of Sodium (FENa) measures the percentage of sodium filtered by the kidneys that is excreted in the urine. It helps distinguish between prerenal azotemia (volume-responsive) and intrinsic renal failure (such as Acute Tubular Necrosis) in patients with acute kidney injury.

## Clinical Use Case
Used in the evaluation of acute kidney injury to differentiate prerenal azotemia from intrinsic renal disease, particularly ATN. Most useful in oliguric patients who are not on diuretics.

## Calculation Steps
1. Obtain simultaneous urine and serum samples for sodium and creatinine
2. Calculate FENa using the formula:
   FENa (%) = (Urine_Na × Serum_Cr) / (Serum_Na × Urine_Cr) × 100
3. Interpret the result based on clinical context

## Interpretation
- **FENa < 1%**: Suggests prerenal azotemia — kidneys are appropriately conserving sodium in response to perceived hypoperfusion. Volume resuscitation is likely to improve renal function.
- **FENa 1–2%**: Indeterminate zone — can be seen in either prerenal or intrinsic causes. Consider clinical context and other findings.
- **FENa > 2%**: Suggests intrinsic renal failure / Acute Tubular Necrosis — tubular damage has impaired sodium reabsorption. Fluid resuscitation alone is unlikely to reverse the injury.

### Caveats
- FENa is less reliable in patients on diuretics (consider Fractional Excretion of Urea instead)
- Can be <1% in some forms of intrinsic disease (e.g., contrast nephropathy, rhabdomyolysis, glomerulonephritis)
- Can be >2% in prerenal states with chronic kidney disease or bicarbonaturia
- Best used in oliguric patients without recent diuretic use

## References
- Espinel CH. The FENa test. Use in the differential diagnosis of acute renal failure. JAMA. 1976;236(6):579-581.
- Miller TR et al. Urinary diagnostic indices in acute renal failure. Ann Intern Med. 1978;89(1):47-50.

## How to Run

python Fractional Excretion of Sodium FENa/scripts/main.py --patient_id <PATIENT_ID>
