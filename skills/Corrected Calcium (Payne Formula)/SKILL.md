---
name: Corrected Calcium (Payne Formula)
description: Corrects total serum calcium for hypoalbuminemia using the Payne formula to determine if hypocalcemia is genuine or artifactually low due to low albumin.
inputs:
  - name: total_calcium
    type: float
    description: Total serum calcium in mg/dL
  - name: albumin
    type: float
    description: Serum albumin in g/dL
outputs:
  - name: corrected_calcium
    type: float
    description: Albumin-corrected calcium in mg/dL
---

# Corrected Calcium (Payne Formula)

## Description
The Payne formula corrects total serum calcium for low albumin levels. About 50% of serum calcium is bound to albumin, so hypoalbuminemia reduces total calcium without necessarily reducing physiologically active ionized calcium. This correction helps distinguish true hypocalcemia from artifactually low total calcium due to hypoalbuminemia.

## Clinical Use Case
Used when a patient has low total calcium and concurrently low albumin (e.g., in critical illness, malignancy, liver disease, nephrotic syndrome, or tumor lysis syndrome). Essential before initiating calcium replacement therapy to avoid iatrogenic hypercalcemia.

## Calculation Steps
1. Obtain total serum calcium (mg/dL) and serum albumin (g/dL) from laboratory results.
2. Apply the Payne formula:
   **Corrected Calcium = Total Calcium + 0.8 × (4.0 − Albumin)**
   - 4.0 g/dL is the reference normal albumin level
   - 0.8 is the correction factor (each 1 g/dL decrease in albumin reduces total calcium by approximately 0.8 mg/dL)
3. Compare corrected calcium to the normal reference range (typically 8.6–10.2 mg/dL).
4. If corrected calcium is below normal → genuine hypocalcemia
   If corrected calcium is within normal range → apparent hypocalcemia (low total calcium due to low albumin only)

## Interpretation
- **Corrected Calcium < 8.6 mg/dL**: Genuine hypocalcemia — requires clinical attention and possible calcium replacement
- **Corrected Calcium 8.6–10.2 mg/dL**: Normal corrected calcium — the low total calcium is explained by hypoalbuminemia alone
- **Corrected Calcium > 10.2 mg/dL**: Corrected hypercalcemia

In the context of tumor lysis syndrome, genuine hypocalcemia (from calcium-phosphate precipitation or vitamin D impairment) raises concern for cardiac arrhythmias, especially with concurrent hyperkalemia and hyperphosphatemia.

## References
- Payne RB et al. Interpretation of serum calcium in patients with abnormal serum proteins. BMJ 1973;4:643-646.
- MDCalc: Corrected Calcium calculator
- Cairo MS, Bishop M. Initial and follow-up evaluation of tumor lysis syndrome. Blood 2004;

## How to Run
bash
python "Corrected Calcium (Payne Formula)/scripts/main.py" --patient_id <PATIENT_ID>
