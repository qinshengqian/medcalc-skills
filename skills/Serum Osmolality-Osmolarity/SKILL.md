---
name: Serum Osmolality/Osmolarity
description: Calculates serum osmolality, osmolar gap, and glucose-corrected sodium to help identify unmeasured osmotically active substances and assess true sodium status in hyperglycemia
inputs:
  - name: sodium
    type: float
    description: Measured serum sodium concentration in mEq/L
  - name: glucose
    type: float
    description: Serum glucose concentration in mg/dL
  - name: bun
    type: float
    description: Blood urea nitrogen concentration in mg/dL
  - name: measured_osmolality
    type: float
    description: Measured serum osmolality in mOsm/kg
  - name: ethanol
    type: float
    description: Serum ethanol concentration in mg/dL (optional, used for ethanol-corrected calculation)
outputs:
  - name: calculated_osmolality
    type: float
    description: Calculated serum osmolality in mOsm/kg (without ethanol correction)
  - name: calculated_osmolality_ethanol_corrected
    type: float
    description: Ethanol-corrected calculated serum osmolality in mOsm/kg (if ethanol available)
  - name: osmolar_gap
    type: float
    description: Difference between measured and calculated osmolality in mOsm/kg (uncorrected)
  - name: osmolar_gap_ethanol_corrected
    type: float
    description: Ethanol-corrected osmolar gap in mOsm/kg (if ethanol available)
  - name: sodium_corrected
    type: float
    description: Glucose-corrected sodium in mEq/L (Measured Na + 1.6 × (Glucose - 100) / 100)
---

# Serum Osmolality/Osmolarity

## Description
This calculator computes the expected (calculated) serum osmolality using standard laboratory values and compares it to the measured serum osmolality to determine the osmolar gap. An elevated osmolar gap suggests the presence of unmeasured osmotically active substances in the blood, such as toxic alcohols (methanol, ethylene glycol, isopropyl alcohol), or other low-molecular-weight substances.

Additionally, for hyperglycemic patients, it calculates the **glucose-corrected sodium** to assess true sodium status, which is critical in managing HHS (Hyperosmolar Hyperglycemic State).

## Clinical Use Case
- Suspected toxic alcohol ingestion (methanol, ethylene glycol, isopropyl alcohol)
- Evaluation of unexplained metabolic acidosis with elevated anion gap
- Assessment of osmotically active solute accumulation
- Differentiation of causes of altered mental status in the emergency/ICU setting
- Evaluation of hyperosmolar hyperglycemic state (HHS) and true sodium status
- Guiding fluid resuscitation strategy in severe hyperglycemia

## Calculation Steps
1. Retrieve sodium (mEq/L), glucose (mg/dL), BUN (mg/dL), measured serum osmolality (mOsm/kg), and ethanol (mg/dL, if available) from laboratory results **drawn at the same time**
2. Calculate **glucose-corrected sodium** for hyperglycemic patients:
   - Corrected Na = Measured Na + 1.6 × (Glucose - 100) / 100 (when glucose > 100 mg/dL)
3. Calculate expected serum osmolality using the standard formula with **MEASURED (uncorrected) sodium**:
   - Calculated Osmolality = 2 × Na(measured) + Glucose/18 + BUN/2.8
   - ⚠️ **IMPORTANT**: Do NOT use the glucose-corrected sodium in this formula, as the Glucose/18 term already accounts for glucose's osmotic contribution. Using corrected sodium would double-count glucose's effect.
4. If ethanol is present, calculate the ethanol-corrected osmolality:
   - Ethanol-Corrected Osmolality = 2 × Na(measured) + Glucose/18 + BUN/2.8 + Ethanol/4.6
5. Calculate the osmolar gap:
   - Osmolar Gap = Measured Osmolality − Calculated Osmolality (uncorrected)
   - Ethanol-Corrected Osmolar Gap = Measured Osmolality − Ethanol-Corrected Osmolality (if ethanol available)
6. Use the ethanol-corrected osmolar gap for clinical interpretation when ethanol is present

## Interpretation

### Osmolar Gap Interpretation
| Osmolar Gap (mOsm/kg) | Interpretation |
|-----------------------|----------------|
| < 10                  | Normal – no significant unmeasured osmoles |
| 10 - 25               | Mildly elevated – consider toxic alcohol or other osmoles; may be early ingestion |
| > 25                  | Significantly elevated – strongly suggests presence of unmeasured osmotically active substances (e.g., toxic alcohols) |
| > 50                  | Markedly elevated – highly suggestive of toxic alcohol poisoning; requires immediate treatment |

### Glucose-Corrected Sodium
- The corrected sodium estimates what the sodium would be if glucose were normalized to 100 mg/dL
- Each 100 mg/dL increase in glucose above 100 mg/dL decreases measured sodium by approximately 1.6 mEq/L due to osmotic water shift
- Corrected sodium helps guide fluid resuscitation in HHS by revealing true sodium status
- If corrected sodium is normal/high → use hypotonic fluids cautiously; risk of hypernatremia with normal saline
- If corrected sodium is low → may use normal saline more liberally

**Important Notes:**
- A normal osmolar gap does NOT rule out toxic alcohol ingestion, as the gap narrows over time as alcohols are metabolized to their toxic metabolites.
- Correlate with anion gap, clinical presentation, and direct alcohol levels when available.
- The bicarbonate level should also be evaluated; low bicarbonate with elevated osmolar gap is classic for methanol or ethylene glycol poisoning.

## References
- Hoffman RS, Smilkstein MJ, Howland MA, Goldfrank LR. Osmol gaps revisited: normal values and limitations. J Toxicol Clin Toxicol. 1993;31(1):81-93.
- Glaser DS. Utility of the serum osmol gap in the diagnosis of methanol or ethylene glycol ingestion. Ann Emerg Med. 1996;27(3):343-346.
- Katz MA. Hyperglycemia-induced hyponatremia—calculation of expected serum sodium depression. N Engl J Med. 1973;289(16):843-844.
- MDCalc: Osmolar Gap Calculator. https://www.mdcalc.com/calc/1016/osmolar-gap

## How to Run
bash
python Serum Osmolality-Osmolarity/scripts/main.py --patient_id <PATIENT_ID>
