---
name: Sodium Correction for Hyperglycemia
description: Corrects measured serum sodium for the dilutional effect of hyperglycemia
inputs:
  - name: measured_sodium
    type: float
    description: Measured serum sodium concentration in mEq/L
  - name: glucose
    type: float
    description: Serum glucose concentration in mg/dL
outputs:
  - name: corrected_sodium
    type: float
    description: Glucose-corrected serum sodium in mEq/L
  - name: sodium_correction_amount
    type: float
    description: The amount of sodium correction applied in mEq/L
---

# Sodium Correction for Hyperglycemia

## Description
This calculator corrects measured serum sodium for the dilutional effect of hyperglycemia. Elevated blood glucose draws water into the extracellular space, causing a dilutional decrease in measured serum sodium. Correcting for this effect reveals the patient's true sodium level and tonicity status.

## Clinical Use Case
Used in patients with significant hyperglycemia (e.g., diabetic ketoacidosis, hyperosmolar hyperglycemic state) where the measured sodium appears low but may be artificially reduced by the osmotic effects of glucose. Accurate sodium correction is critical for:
- Assessing true tonicity status
- Selecting appropriate IV fluids
- Avoiding dangerous osmolar shifts during treatment
- Determining whether concurrent hyponatremia truly exists

## Calculation Steps
1. Obtain measured serum sodium (mEq/L) and glucose (mg/dL) from the same blood draw
2. If glucose is in mmol/L, convert to mg/dL: Glucose (mg/dL) = Glucose (mmol/L) × 18.018
3. If sodium is in mmol/L, note that mmol/L = mEq/L for sodium (no conversion needed)
4. Apply the correction formula:
   **Corrected Na⁺ = Measured Na⁺ + 1.6 × (Glucose − 100) / 100**
   - For every 100 mg/dL glucose above 100 mg/dL, add 1.6 mEq/L to the measured sodium
   - If glucose ≤ 100 mg/dL, no correction is applied

## Interpretation
- **Corrected Na⁺ < 135 mEq/L**: True hyponatremia exists alongside hyperglycemia — consider both conditions in management
- **Corrected Na⁺ 135–145 mEq/L**: Normal sodium after correction — the apparent hyponatremia is purely dilutional from hyperglycemia
- **Corrected Na⁺ > 145 mEq/L**: True hypernatremia — the patient is hypertonic and requires careful free water management

### Clinical Implications for Fluid Selection
- In HHS/DKA, the corrected sodium helps determine whether to use isotonic or hypotonic fluids
- If corrected Na⁺ is normal or high: 0.9% NaCl is appropriate initial fluid
- If corrected Na⁺ is low even after correction: may need to address concurrent hyponatremia
- Rapid changes in osmolality must be avoided to prevent cerebral edema or osmotic demyelination

## References
- Katz MA. Hyperglycemia-induced hyponatremia—calculation of expected serum sodium depression. N Engl J Med. 1973;289(16):843-844.
- Hillier TA, Abbott RD, Barrett EJ. Hyponatremia: evaluating the correction factor for hyperglycemia. Am J Med. 1999;106(4):399-403.
- MDCalc: Sodium Correction for Hyperglycemia

## How to Run
bash
python "Sodium Correction for Hyperglycemia/scripts/main.py" --patient_id <PATIENT_ID>
