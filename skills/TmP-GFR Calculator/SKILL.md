---
name: TmP/GFR (Tubular Maximum Reabsorption of Phosphate) Calculator
description: Calculates the tubular maximum reabsorption of phosphate normalized to GFR (TmP/GFR), a measure of renal phosphate handling that helps distinguish PTH-mediated phosphate wasting from other causes of hypophosphatemia.
inputs:
  - name: serum_phosphate
    type: float
    description: Serum phosphate level in mg/dL
  - name: urine_phosphate
    type: float
    description: Spot urine phosphate concentration in mg/dL
  - name: serum_creatinine
    type: float
    description: Serum creatinine level in mg/dL
  - name: urine_creatinine
    type: float
    description: Spot urine creatinine concentration in mg/dL
outputs:
  - name: tmp_gfr
    type: float
    description: TmP/GFR value in mg/dL (normal range ~2.5-4.2 mg/dL in adults)
  - name: fe_phosphate
    type: float
    description: Fractional excretion of phosphate as a percentage
---

# TmP/GFR (Tubular Maximum Reabsorption of Phosphate) Calculator

## Description
TmP/GFR represents the theoretical maximum rate at which the renal tubules can reabsorb phosphate, normalized to the glomerular filtration rate. It is the single most useful integrative measure of renal phosphate handling, as it accounts for both serum phosphate level and renal phosphate clearance in one value.

## Clinical Use Case
- Evaluating the mechanism of hypophosphatemia (renal phosphate wasting vs. non-renal causes)
- Confirming PTH-mediated renal phosphate wasting in suspected primary hyperparathyroidism
- Distinguishing between PTH-driven phosphate loss and other renal tubular defects
- Assessing phosphate handling in FGF23-mediated phosphate wasting disorders (e.g., tumor-induced osteomalacia, X-linked hypophosphatemia)

## Calculation Steps

### Step 1: Calculate Fractional Excretion of Phosphate (FeP)
FeP = (Urine Phosphate × Serum Creatinine) / (Serum Phosphate × Urine Creatinine)

### Step 2: Calculate TmP/GFR
TmP/GFR = Serum Phosphate × (1 - FeP)

Or equivalently:
TmP/GFR = Serum Phosphate - (Urine Phosphate × Serum Creatinine) / Urine Creatinine

Both formulas yield the same result.

## Interpretation
- **Normal range**: ~2.5–4.2 mg/dL in adults (varies slightly by age and lab)
- **Low TmP/GFR (<2.5 mg/dL)**: Indicates renal phosphate wasting — the kidneys are failing to reabsorb phosphate appropriately despite low serum levels
  - Primary hyperparathyroidism (PTH inhibits proximal tubular phosphate reabsorption)
  - FGF23-mediated disorders (oncogenic osteomalacia, XLH)
  - Fanconi syndrome / proximal tubular dysfunction
- **Normal or High TmP/GFR**: Indicates appropriate renal conservation of phosphate — hypophosphatemia is due to non-renal causes
  - Dietary phosphate deficiency
  - Malabsorption
  - Phosphate-binding antacid use
  - Refeeding syndrome (early phase)

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
1. Walton RJ, Bijvoet OLM. Nomogram for derivation of renal threshold phosphate concentration. Lancet. 1975;2(7929):309-310.
2. Payne RB. Renal tubular reabsorption of phosphate (TmP/GFR): nomogram and BPATS. Ann Clin Biochem. 1998;35(Pt 2):264-268.
3. Kanis JA. Vitamin D, calcium, and phosphate. In: Clinical Medicine, 4th ed. 1999.