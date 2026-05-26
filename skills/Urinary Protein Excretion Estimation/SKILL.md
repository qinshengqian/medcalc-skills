---
name: Urinary Protein Excretion Estimation
description: Quantifies 24-hour proteinuria using protein/creatinine ratio from a single urine sample.
inputs:
  - name: urine_protein
    type: float
    description: Urine protein concentration in mg/dL from a random (spot) urine sample
  - name: urine_creatinine
    type: float
    description: Urine creatinine concentration in mg/dL from the same random urine sample
outputs:
  - name: protein_creatinine_ratio
    type: float
    description: Spot urine protein-to-creatinine ratio (mg/mg), which approximates g/day of protein excretion
  - name: estimated_24hr_protein_mg
    type: float
    description: Estimated 24-hour urinary protein excretion in mg/day
---

# Urinary Protein Excretion Estimation

## Description
Quantifies 24-hour proteinuria with protein/creatinine ratio from a single urine sample. The spot urine protein-to-creatinine ratio (UPCR) provides a reliable estimate of 24-hour urine protein excretion, avoiding the need for a timed 24-hour urine collection.

## Clinical Use Case
Used when a rapid assessment of proteinuria is needed, particularly in:
- Evaluating suspected preeclampsia in pregnant patients
- Screening for and monitoring proteinuric kidney disease
- Assessing response to therapy in patients with known proteinuria
- Situations where 24-hour urine collection is impractical or unreliable

## Calculation Steps
1. Obtain urine protein (mg/dL) and urine creatinine (mg/dL) from the same random (spot) urine sample.
   - Avoid using overnight or first morning void as the urine sample.
2. Calculate the Protein/Creatinine Ratio: UPCR = Urine Protein (mg/dL) / Urine Creatinine (mg/dL)
3. Estimate 24-hour protein excretion: UPEE (mg/day) = UPCR × 1000
   - Note: The UPCR in mg/mg is numerically equivalent to g/day of protein excretion.

## Interpretation
- **Normal**: UPCR < 0.2 mg/mg (< 200 mg/day)
- **Microalbuminuria**: UPCR 0.2–0.3 mg/mg (200–300 mg/day)
- **Significant proteinuria**: UPCR > 0.3 mg/mg (> 300 mg/day)
  - In pregnancy, UPCR ≥ 0.3 mg/mg (≥ 300 mg/day) meets diagnostic criteria for preeclampsia proteinuria
- **Nephrotic-range proteinuria**: UPCR > 3.5 mg/mg (> 3500 mg/day)
  - Associated with nephrotic syndrome in adults
- **Prognostic significance**: A decrease in protein excretion to < 2 g/day is associated with improved long-term prognosis

## References
- MDCalc: Urinary Protein Excretion Estimation (https://www.mdcalc.com/calc/3945/urinary-protein-excretion-estimation)
- Ginsberg JM, et al. Use of single voided urine samples for estimation of proteinuria. N Engl J Med. 1983;309(25):1543-1546.
- KDIGO Clinical Practice Guidelines for Glomerulonephritis

## How to Run
bash
python "Urinary Protein Excretion Estimation/scripts/main.py" --patient_id <PATIENT_ID>
