---
name: Fractional Excretion of Calcium (FeCa) Calculator
description: Calculates the fractional excretion of calcium (FeCa) to help distinguish between primary hyperparathyroidism (PHPT) and familial hypocalciuric hypercalcemia (FHH).
inputs:
  - name: urine_calcium
    type: float
    description: Spot urine calcium concentration in mg/dL
  - name: serum_creatinine
    type: float
    description: Serum creatinine concentration in mg/dL
  - name: serum_calcium
    type: float
    description: Serum total calcium concentration in mg/dL (measured, not corrected)
  - name: urine_creatinine
    type: float
    description: Spot urine creatinine concentration in mg/dL
outputs:
  - name: feca
    type: float
    description: Fractional excretion of calcium as a percentage (%)
  - name: interpretation
    type: string
    description: Clinical interpretation of the FeCa result
---

# Fractional Excretion of Calcium (FeCa) Calculator

## Description
The Fractional Excretion of Calcium (FeCa) measures the proportion of filtered calcium that is excreted by the kidneys. It is a key diagnostic tool for differentiating primary hyperparathyroidism (PHPT) from familial hypocalciuric hypercalcemia (FHH).

## Clinical Use Case
When a patient presents with hypercalcemia, distinguishing between PHPT and FHH is critical because PHPT may warrant surgical intervention (parathyroidectomy) while FHH is a benign condition requiring no treatment. FeCa complements the Calcium/Creatinine Clearance Ratio (CCCR) and is particularly useful when the CCCR falls in an indeterminate range.

## Calculation Steps
1. Obtain spot urine calcium (U_Ca) in mg/dL
2. Obtain spot urine creatinine (U_Cr) in mg/dL
3. Obtain serum total calcium (S_Ca) in mg/dL (use measured, not albumin-corrected)
4. Obtain serum creatinine (S_Cr) in mg/dL
5. Calculate: FeCa (%) = [(U_Ca × S_Cr) / (S_Ca × U_Cr)] × 100

## Interpretation
- **FeCa < 1%**: Suggests Familial Hypocalciuric Hypercalcemia (FHH) — inappropriate renal calcium retention due to altered CASR sensing
- **FeCa 1–2%**: Indeterminate — consider additional testing (genetic testing for CASR mutation, 24-hour urine calcium, family screening)
- **FeCa > 2%**: Suggests Primary Hyperparathyroidism (PHPT) — appropriate calciuric response to hypercalcemia

## Important Notes
- Use measured (total) serum calcium, not albumin-corrected calcium, for the FeCa calculation
- FeCa is related to CCCR by: FeCa = CCCR × 100
- A 24-hour urine collection is preferred when spot urine results are equivocal
- FeCa should be interpreted alongside clinical context, PTH levels, and other diagnostic criteria

## References
- Marx SJ. Hyperparathyroid and hypoparathyroid disorders. N Engl J Med. 2000;343(25):1863-1875.
- Christensen SE, Nissen PH, Vestergaard P, Heickendorff L, Brixen K, Mosekilde L. Discriminative power of three indices of renal calcium excretion for the distinction between familial hypocalciuric hypercaemia and primary hyperparathyroidism: a case-control study. Eur J Endocrinol. 2008;159(6):759-767.

## How to Run
bash
python "Fractional Excretion of Calcium FeCa Calculator/scripts/main.py" --patient_id <PATIENT_ID>
