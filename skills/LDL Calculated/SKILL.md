---
name: LDL Calculated
description: Calculates LDL cholesterol using the Friedewald formula from total cholesterol, HDL cholesterol, and triglycerides.
inputs:
  - name: total_cholesterol
    type: float
    description: Total cholesterol in mg/dL
  - name: hdl_cholesterol
    type: float
    description: HDL cholesterol in mg/dL
  - name: triglycerides
    type: float
    description: Triglycerides in mg/dL
outputs:
  - name: ldl_calculated
    type: float
    description: Calculated LDL cholesterol in mg/dL
---

# LDL Calculated

## Description
Calculates LDL cholesterol using the Friedewald formula. This is the standard method for estimating LDL cholesterol when a direct LDL measurement is not available.

## Clinical Use Case
Used in cardiovascular risk assessment and lipid management to determine LDL cholesterol levels, which are central to decisions about statin therapy and treatment goals. Particularly important for patients with diabetes, hypertension, family history of premature CVD, or other risk factors.

## Calculation Steps
1. Retrieve the patient's fasting lipid panel results: Total Cholesterol, HDL Cholesterol, and Triglycerides from the laboratory_result table.
2. Apply the Friedewald formula:
   **LDL (mg/dL) = Total Cholesterol − HDL Cholesterol − Triglycerides / 5**
3. Validate the result: The Friedewald formula is only valid when Triglycerides < 400 mg/dL. If Triglycerides ≥ 400 mg/dL, direct LDL measurement is required.

## Interpretation
- LDL < 100 mg/dL: Optimal
- LDL 100–129 mg/dL: Near/Above optimal
- LDL 130–159 mg/dL: Borderline high
- LDL 160–189 mg/dL: High
- LDL ≥ 190 mg/dL: Very high

For patients with diabetes (especially with additional risk factors), guidelines generally recommend LDL < 70 mg/dL or < 100 mg/dL depending on risk category.

## References
- Friedewald WT, Levy RI, Fredrickson DS. Estimation of the concentration of low-density lipoprotein cholesterol in plasma, without use of the preparative ultracentrifuge. Clinical Chemistry. 1972;18(6):499-502.
- 2018 AHA/ACC/AACVPR/AAPA/ABC/ACPM/ADA/AGS/APhA/ASPC/NLA/PCNA Guideline on the Management of Blood Cholesterol.

## How to Run
bash
python LDL\ Calculated/scripts/main.py --patient_id <PATIENT_ID>
