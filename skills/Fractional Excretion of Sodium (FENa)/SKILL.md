---
name: Fractional Excretion of Sodium (FENa)
description: Determines if acute kidney injury is due to prerenal or intrinsic renal pathology by measuring the percentage of sodium filtered by the kidneys that is excreted in the urine.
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
  - name: fena
    type: float
    description: Fractional excretion of sodium as a percentage
  - name: interpretation
    type: string
    description: Clinical interpretation (prerenal, indeterminate, or intrinsic)
---

# Fractional Excretion of Sodium (FENa)

## Description
Fractional Excretion of Sodium (FENa) measures the percentage of sodium filtered by the glomerulus that is ultimately excreted in the urine. It is a key diagnostic tool used to differentiate prerenal azotemia (volume-responsive) from intrinsic acute kidney injury (such as acute tubular necrosis) in patients with acute kidney injury.

## Clinical Use Case
FENa is most useful in the setting of oliguric acute kidney injury when the clinician needs to distinguish between:
- **Prerenal azotemia**: Kidneys are still functioning properly, conserving sodium in response to perceived hypoperfusion. Aggressive fluid resuscitation is appropriate.
- **Intrinsic renal injury (ATN)**: Tubular damage has impaired the kidney's ability to reabsorb sodium. Fluid resuscitation alone will not reverse the injury.

## Calculation Steps
1. Obtain simultaneous urine and serum samples for sodium and creatinine
2. Apply the formula:
   
   **FENa = (Urine_Na × Serum_Cr) / (Serum_Na × Urine_Cr) × 100**

3. Interpret the result based on clinical context

## Interpretation
| FENa Value | Interpretation | Clinical Significance |
|------------|---------------|---------------------|
| < 1% | Prerenal azotemia | Kidneys conserving sodium appropriately; likely volume-responsive; aggressive fluid resuscitation warranted |
| 1–2% | Indeterminate | Gray zone; consider clinical context, diuretic use, and other factors |
| > 2% | Intrinsic renal injury (ATN) | Tubular damage with impaired sodium reabsorption; fluids alone unlikely to reverse; consider nephrology consult |

### Important Caveats
- **Diuretic use**: FENa may be falsely elevated in patients on diuretics (consider FEUrea instead)
- **Chronic kidney disease**: Baseline FENa may already be elevated
- **Early ATN**: May initially present with low FENa before tubular injury becomes established
- **Contrast nephropathy / rhabdomyolysis**: Can present with low FENa despite intrinsic injury

## How to Run
bash
python "Fractional Excretion of Sodium (FENa)/scripts/main.py" --patient_id <PATIENT_ID>


The script will automatically query the EHR database for the required lab values (urine sodium, urine creatinine, serum sodium, serum creatinine) and calculate FENa.

## References
- Espinel CH. The FENa test. Use in the differential diagnosis of acute renal failure. JAMA. 1976;236(6):579-581.
- Miller TR, et al. Urinary diagnostic indices in acute renal failure. Ann Intern Med. 1978;89(1):47-50.
- Rose BD, Post TW. Clinical Physiology of Acid-Base and Electrolyte Disorders. 5th ed. McGraw-Hill; 2001.