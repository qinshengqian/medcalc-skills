---
name: TmP/GFR (Tubular Maximum Reabsorption of Phosphate) Calculator
description: Calculates the tubular maximum reabsorption of phosphate per unit GFR (TmP/GFR) from spot urine and serum values, used to assess renal phosphate handling and distinguish PTH-mediated phosphate wasting from other causes of hypophosphatemia.
inputs:
  - name: serum_phosphate
    type: float
    description: Serum phosphate concentration in mg/dL
  - name: urine_phosphate
    type: float
    description: Spot urine phosphate concentration in mg/dL
  - name: serum_creatinine
    type: float
    description: Serum creatinine concentration in mg/dL
  - name: urine_creatinine
    type: float
    description: Spot urine creatinine concentration in mg/dL
outputs:
  - name: tmp_gfr
    type: float
    description: Tubular maximum reabsorption of phosphate per unit GFR in mg/dL
  - name: fractional_excretion_phosphate
    type: float
    description: Fractional excretion of phosphate as a percentage (FePi%)
---

# TmP/GFR (Tubular Maximum Reabsorption of Phosphate) Calculator

## Description
TmP/GFR represents the theoretical maximum rate at which the renal tubules can reabsorb phosphate, normalized to glomerular filtration rate. It reflects the renal phosphate threshold — the serum phosphate level below which the kidneys reabsorb virtually all filtered phosphate and above which phosphate appears in the urine.

## Clinical Use Case
- **Evaluating hypophosphatemia**: Distinguishes renal phosphate wasting (low TmP/GFR) from non-renal causes (normal/high TmP/GFR)
- **Primary hyperparathyroidism**: PTH reduces TmP/GFR, causing renal phosphate wasting and hypophosphatemia
- **Familial hypophosphatemic rickets**: Very low TmP/GFR due to inherited tubular defect
- **Tumor-induced osteomalacia**: Low TmP/GFR due to FGF23-mediated phosphate wasting
- **Monitoring phosphate therapy**: Guides supplementation in renal tubular disorders

## Calculation Steps

### Step 1: Calculate Fractional Excretion of Phosphate (FePi)
FePi = (Urine Phosphate × Serum Creatinine) / (Serum Phosphate × Urine Creatinine)
FePi% = FePi × 100

### Step 2: Calculate TmP/GFR
TmP/GFR = Serum Phosphate × (1 - FePi)

Equivalently:
TmP/GFR = Serum Phosphate - (Urine Phosphate × Serum Creatinine) / Urine Creatinine

## Interpretation

| TmP/GFR (mg/dL) | Interpretation |
|-----------------|----------------|
| 2.5 – 4.2 | Normal range (varies by age/sex) |
| < 2.5 | Renal phosphate wasting — suggests PTH excess, FGF23 excess, or tubular defect |
| > 4.2 | Renal phosphate retention — suggests hypoparathyroidism or renal failure |

### Key Clinical Correlations:
- **Primary hyperparathyroidism**: Low TmP/GFR (typically 1.0–2.5 mg/dL) due to PTH-mediated inhibition of phosphate reabsorption
- **FHH (Familial Hypocalciuric Hypercalcemia)**: Normal or mildly reduced TmP/GFR
- **Oncogenic osteomalacia**: Very low TmP/GFR (often <1.0 mg/dL) due to FGF23
- **Non-renal hypophosphatemia** (e.g., malnutrition, refeeding): Normal or elevated TmP/GFR

## How to Run

python "TmP-GFR Tubular Maximum Reabsorption of Phosphate Calculator/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Walton RJ, Bijvoet OLM. Nomogram for derivation of renal threshold phosphate concentration. Lancet. 1975;2(7929):309-310.
2. Payne RB. Renal tubular reabsorption of phosphate (TmP/GFR): nomogram and standard values. Clin Chim Acta. 1998;269(1):71-78.
3. Bielesz B, et al. The TmP/GFR as a diagnostic tool in phosphate wasting disorders. J Bone Miner Res. 2020.