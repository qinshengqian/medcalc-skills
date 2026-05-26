---
name: Calcium Correction for Hypoalbuminemia and Hyperalbuminemia
description: Corrects serum calcium level based on albumin concentration to account for the effect of abnormal albumin levels on total calcium readings.
inputs:
  - name: measured_calcium
    type: float
    description: Measured total serum calcium in mg/dL
  - name: serum_albumin
    type: float
    description: Measured serum albumin in g/dL
outputs:
  - name: corrected_calcium
    type: float
    description: Albumin-corrected serum calcium in mg/dL
---

# Calcium Correction for Hypoalbuminemia and Hyperalbuminemia

## Description
This calculator corrects measured total serum calcium for abnormal albumin levels. About half of circulating calcium is bound to albumin, so hypoalbuminemia makes total calcium appear falsely low, while hyperalbuminemia makes it appear falsely high. The correction provides an estimate of what the calcium level would be if albumin were normal (4.0 g/dL).

## Clinical Use Case
Used when a patient has an abnormal serum albumin level and a total calcium measurement that may not reflect the true physiologically active (ionized) calcium. Common in critically ill patients, liver disease, nephrotic syndrome, and malnutrition.

## Calculation Steps
1. Retrieve measured total calcium (mg/dL) and serum albumin (g/dL) from laboratory results.
2. Apply the formula: **Corrected Calcium = Measured Calcium + 0.8 × (4.0 - Serum Albumin)**
3. Compare the corrected calcium to the normal reference range (typically 8.6–10.2 mg/dL).

## Interpretation
- **Corrected Calcium < 8.6 mg/dL**: Hypocalcemia — may cause muscle cramps, paresthesias, seizures
- **Corrected Calcium 8.6–10.2 mg/dL**: Normal calcium
- **Corrected Calcium > 10.2 mg/dL**: Hypercalcemia — may cause fatigue, polyuria, confusion, kidney stones

## References
- Payne RB, Little AJ, Williams RB, Milner JR. Interpretation of serum calcium in patients with abnormal serum proteins. Br Med J. 1973;4(5893):643-646.
- MDCalc: Corrected Calcium calculator

## How to Run
bash
python "Calcium Correction for Hypoalbuminemia and Hyperalbuminemia/scripts/main.py" --patient_id <PATIENT_ID>
