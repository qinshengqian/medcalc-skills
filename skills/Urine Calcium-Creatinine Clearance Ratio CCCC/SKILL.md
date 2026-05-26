---
name: Urine Calcium/Creatinine Clearance Ratio (CCCC) Calculator
description: Calculates the calcium/creatinine clearance ratio to differentiate primary hyperparathyroidism from familial hypocalciuric hypercalcemia
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for retrieving lab values from EHR
outputs:
  - name: cccr
    type: float
    description: Calcium/Creatinine Clearance Ratio as a percentage
  - name: interpretation
    type: string
    description: Clinical interpretation of the CCCR value
---

# Urine Calcium/Creatinine Clearance Ratio (CCCC) Calculator

## Description
The Calcium/Creatinine Clearance Ratio (CCCC) is a diagnostic tool used to differentiate between primary hyperparathyroidism (PHPT) and familial hypocalciuric hypercalcemia (FHH). Both conditions present with hypercalcemia, but their management differs significantly—PHPT may warrant surgical intervention while FHH is typically managed conservatively.

## Clinical Use Case
- Used when a patient presents with hypercalcemia and the differential diagnosis includes primary hyperparathyroidism vs. familial hypocalciuric hypercalcemia
- Helps determine if renal calcium handling is appropriate (PHPT) or shows inappropriate calcium retention (FHH)
- Guides decision-making regarding surgical referral vs. conservative management

## Calculation Steps
1. Retrieve from EHR:
   - Serum calcium (albumin-corrected, mg/dL)
   - Serum creatinine (mg/dL)
   - Spot urine calcium (mg/dL)
   - Spot urine creatinine (mg/dL)
2. Calculate the ratio:
   CCCR = (Urine Ca × Serum Cr) / (Serum Ca × Urine Cr) × 100
3. Interpret the result:
   - CCCR < 0.01 (<1%): Suggests FHH (inappropriate renal calcium retention)
   - CCCR 0.01–0.02 (1–2%): Indeterminate zone; consider additional testing (e.g., genetic testing for CASR mutations)
   - CCCR > 0.02 (>2%): Suggests PHPT (appropriate renal calcium excretion relative to filtered load)

## Interpretation
| CCCR Range | Interpretation |
|------------|---------------|
| < 0.01 (<1%) | Familial Hypocalciuric Hypercalcemia (FHH) likely |
| 0.01–0.02 (1–2%) | Indeterminate — consider genetic testing |
| > 0.02 (>2%) | Primary Hyperparathyroidism (PHPT) likely |

## Important Notes
- Use albumin-corrected serum calcium for the most accurate result
- Spot urine samples are acceptable; 24-hour collection is not required
- The test is most reliable when performed on a fasting morning sample
- CCCR should be interpreted alongside clinical context, PTH levels, and other findings

## References
- Christensen SE, Nissen PH, Vestergaard P, Heickendorff L, Brixen K, Mosekilde L. Discriminative power of three indices of renal calcium excretion for the distinction between primary hyperparathyroidism and familial hypocalciuric hypercalcaemia. Clin Endocrinol (Oxf). 2008;69(5):713-719.
- Marx SJ, Attie MF, Levine MA, Spiegel AM, Downs RW Jr, Lasker RD. The hypocalciuric or benign variant of familial hypercalcemia: clinical and biochemical features in fifteen kindreds. Medicine (Baltimore). 1981;60(6):397-412.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>

The script will automatically retrieve the required lab values from the EHR database and compute the CCCR.