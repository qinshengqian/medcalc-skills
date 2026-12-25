---
name: Anion Gap
description: Calculates the serum anion gap to evaluate metabolic acidosis, with optional albumin correction and delta ratio analysis.
inputs:
  - name: sodium
    type: float
    description: Serum sodium concentration in mEq/L
  - name: chloride
    type: float
    description: Serum chloride concentration in mEq/L
  - name: bicarbonate
    type: float
    description: Serum bicarbonate (CO2) concentration in mEq/L
  - name: albumin
    type: float
    description: Serum albumin concentration in g/dL (optional, for corrected AG)
outputs:
  - name: anion_gap
    type: float
    description: Calculated anion gap in mEq/L
  - name: corrected_anion_gap
    type: float
    description: Albumin-corrected anion gap in mEq/L
  - name: delta_ratio
    type: float
    description: Delta AG / Delta HCO3 ratio for mixed acid-base disorder assessment
---

# Anion Gap

## Description
The anion gap (AG) is the difference between measured cations and measured anions in serum. It is a critical tool for differentiating causes of metabolic acidosis into high anion gap (HAGMA) and normal anion gap (NAGMA) categories.

## Clinical Use Case
- Evaluating the etiology of metabolic acidosis (HAGMA vs NAGMA)
- Assessing severity of organic acid accumulation (lactic acidosis, ketoacidosis, uremia, toxin ingestion)
- Differentiating toxic alcohol ingestion (methanol, ethylene glycol) from other causes of HAGMA
- Evaluating mixed acid-base disorders via delta ratio
- In tumor lysis syndrome: elevated AG suggests accumulating uric acid, phosphoric acid, and lactic acid
- Determining need for renal replacement therapy

## Calculation Steps
1. **Anion Gap** = Na⁺ - (Cl⁻ + HCO₃⁻)
   - Normal range: 8-12 mEq/L
   - Values > 12 indicate high anion gap metabolic acidosis

2. **Albumin-Corrected Anion Gap** = AG + 2.5 × (4.0 - albumin)
   - Each 1 g/dL decrease in albumin below 4.0 reduces AG by ~2.5 mEq/L
   - Important in hypoalbuminemic patients (e.g., cirrhosis, nephrotic syndrome, critical illness)

3. **Delta Ratio** (ΔAG/ΔHCO₃) = (AG - 12) / (24 - HCO₃)
   - Ratio < 1: Concurrent NAGMA
   - Ratio 1-2: Pure HAGMA
   - Ratio > 2: Concurrent metabolic alkalosis or respiratory acidosis

## Interpretation
| AG Value | Interpretation |
|----------|---------------|
| 8-12 mEq/L | Normal |
| > 12 mEq/L | High anion gap metabolic acidosis (MUDPILES: Methanol, Uremia, DKA, Propylene glycol, Isoniazid/Iron, Lactic acidosis, Ethylene glycol, Salicylates) |
| < 8 mEq/L | Low anion gap (hypoalbuminemia, paraproteinemia, hypercalcemia, hypermagnesemia) |

## References
- Oh MS, Carroll HJ. The anion gap. N Engl J Med. 1977;297(15):814-817.
- Emmett M. Anion gap interpretation: the old and the new. Nat Clin Pract Nephrol. 2006;2(1):4-5.
- Cairo-Bishop TLS classification and management guidelines

## How to Run
bash
python Anion\ Gap/scripts/main.py --patient_id <PATIENT_ID>
