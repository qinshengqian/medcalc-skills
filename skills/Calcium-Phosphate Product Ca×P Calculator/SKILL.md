---
name: Calcium-Phosphate Product (Ca×P) Calculator
description: Calculates the calcium-phosphate product (Ca×P) to assess extraskeletal calcification risk, particularly in patients with CKD and hypercalcemia.
inputs:
  - name: corrected_calcium
    type: float
    description: Albumin-corrected serum calcium level in mg/dL
  - name: phosphate
    type: float
    description: Serum phosphate (phosphorus) level in mg/dL
outputs:
  - name: ca_p_product
    type: float
    description: Calcium-phosphate product in mg²/dL²
---

# Calcium-Phosphate Product (Ca×P) Calculator

## Description
The calcium-phosphate product (Ca×P) is calculated by multiplying the serum calcium concentration (mg/dL) by the serum phosphate concentration (mg/dL). It is a clinically useful marker for assessing the risk of extraskeletal (soft tissue) calcification, particularly in patients with chronic kidney disease (CKD) and mineral bone disorder (CKD-MBD).

## Clinical Use Case
This calculator is used when evaluating patients with hypercalcemia and/or hyperphosphatemia, especially those with compromised kidney function. An elevated Ca×P product increases the risk of vascular calcification, calciphylaxis, and other soft tissue calcifications. It guides clinicians on how cautiously to approach calcium and vitamin D therapies.

## Calculation Steps
1. Obtain the albumin-corrected serum calcium in mg/dL
2. Obtain the serum phosphate level in mg/dL
3. Calculate: Ca×P = corrected_calcium × phosphate

## Interpretation
- **Ca×P < 55 mg²/dL²**: Generally considered acceptable; lower risk of extraskeletal calcification
- **Ca×P ≥ 55 mg²/dL²**: Elevated; significantly increased risk of extraskeletal calcification, especially in CKD patients
- KDOQI and KDIGO guidelines recommend keeping Ca×P below 55 mg²/dL² in CKD Stage 5D patients
- For earlier CKD stages (G3a-G4), maintaining Ca×P in the normal range is advisable

## References
- KDOQI Clinical Practice Guidelines for Bone Metabolism and Disease in CKD
- KDIGO 2017 Clinical Practice Guideline Update for the Diagnosis, Evaluation, Prevention, and Treatment of CKD-MBD

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
