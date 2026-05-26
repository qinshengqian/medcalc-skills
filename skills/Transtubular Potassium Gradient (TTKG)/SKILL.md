---
name: Transtubular Potassium Gradient (TTKG)
description: Calculates the TTKG to assess whether the kidneys are appropriately handling potassium in the setting of hypo- or hyperkalemia. Helps distinguish renal vs. extrarenal causes of potassium imbalance.
inputs:
  - name: serum_potassium
    type: float
    description: Serum potassium concentration in mEq/L
  - name: urine_potassium
    type: float
    description: Urine potassium concentration in mEq/L
  - name: serum_osmolality
    type: float
    description: Serum osmolality in mOsm/kg
  - name: urine_osmolality
    type: float
    description: Urine osmolality in mOsm/kg
outputs:
  - name: ttkg
    type: float
    description: Transtubular potassium gradient value
  - name: interpretation
    type: string
    description: Clinical interpretation of the TTKG result
---

# Transtubular Potassium Gradient (TTKG)

## Description
The TTKG estimates the potassium concentration in the cortical collecting duct (CCD) corrected for water reabsorption. It assesses whether the kidney is appropriately handling potassium in response to the patient's serum potassium level — either conserving potassium in hypokalemia or excreting it in hyperkalemia.

## Clinical Use Case
Used in the evaluation of potassium disorders to determine whether renal potassium handling is appropriate. In hyperkalemia, a low TTKG suggests impaired distal tubular potassium secretion (e.g., hypoaldosteronism, tubular resistance), while a high TTKG suggests the kidneys are excreting appropriately and the cause is extrarenal. In hypokalemia, a high TTKG indicates inappropriate renal potassium wasting (e.g., renal tubular acidosis, hyperaldosteronism, diuretics), while a low TTKG suggests appropriate renal conservation and an extrarenal cause.

## Calculation Steps
1. Obtain serum potassium (mEq/L), urine potassium (mEq/L), serum osmolality (mOsm/kg), and urine osmolality (mOsm/kg).
2. Verify that urine osmolality > serum osmolality (prerequisite for valid TTKG — ensures ADH is acting and the cortical collecting duct is water-impermeable-equivalent).
3. Calculate TTKG = (Urine K × Serum Osm) / (Serum K × Urine Osm)

## Interpretation

### In Hyperkalemia (Serum K > 5.0 mEq/L)
| TTKG Range | Interpretation |
|------------|----------------|
| < 3        | Strongly suggests impaired distal K+ secretion (mineralocorticoid deficiency/resistance); inadequate renal K+ excretion |
| 3 - 7      | Suggests impaired distal K+ secretion relative to hyperkalemic stimulus; renal response is inadequate |
| 7 - 10     | Borderline appropriate response to hyperkalemia; may still indicate some impairment |
| > 10       | Appropriate renal response to hyperkalemia; suggests extrarenal cause of hyperkalemia |

### In Hypokalemia (Serum K < 3.5 mEq/L)
| TTKG Range | Interpretation |
|------------|----------------|
| < 2        | Appropriate renal potassium conservation; suggests extrarenal cause (transcellular shift, GI losses, inadequate intake) |
| 2 - 4      | Borderline — some conservation but may be inadequate; consider both renal and extrarenal contributions |
| 4 - 7      | Inappropriate renal potassium wasting; consider renal tubular acidosis, diuretics, mineralocorticoid excess, or Mg depletion |
| > 7        | Markedly inappropriate renal potassium wasting; strongly suggests renal tubular acidosis (Type 1 or 2), hyperaldosteronism, diuretic effect, or severe magnesium depletion |

### In Normokalemia (Serum K 3.5–5.0 mEq/L)
| TTKG Range | Interpretation |
|------------|----------------|
| < 3        | Low distal K+ secretion; suppressed aldosterone or low K+ intake |
| 3 - 12     | Normal range (typically 6–12) |
| > 12       | Elevated; may indicate mineralocorticoid excess or high K+ intake |

**Note:** In hyperkalemia, an appropriate renal response should yield TTKG > 7–10. In hypokalemia, appropriate conservation should yield TTKG < 2–3.

## Prerequisites
- Urine osmolality must be greater than serum osmolality for the TTKG to be valid (ensures ADH-mediated water reabsorption in the collecting duct).
- If urine osmolality ≤ serum osmolality, the TTKG is not reliable.

## References
- Ethier JH, Kamel KS, Magner PO, et al. The transtubular potassium concentration in patients with hypoaldosteronism and hyperaldosteronism. Am J Kidney Dis. 1990;15(2):149-154.
- Choi MJ, Ziyadeh FN. The Utility of the Transtubular Potassium Gradient in the Evaluation of Hyperkalemia. J Am Soc Nephrol. 2008;19(3):424-426.

## How to Run
bash
python "Transtubular Potassium Gradient (TTKG)/scripts/main.py" --patient_id <PATIENT_ID>
