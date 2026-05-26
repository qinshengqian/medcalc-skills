---
name: HOMA-IR (Homeostatic Model Assessment for Insulin Resistance)
description: Calculates insulin resistance using fasting glucose and fasting insulin values
inputs:
  - name: fasting_glucose_mg_dL
    type: float
    description: Fasting plasma glucose in mg/dL
  - name: fasting_insulin_uIU_mL
    type: float
    description: Fasting plasma insulin in uIU/mL
outputs:
  - name: homa_ir
    type: float
    description: HOMA-IR value indicating degree of insulin resistance
---

# HOMA-IR (Homeostatic Model Assessment for Insulin Resistance)

## Description
HOMA-IR is a method used to quantify insulin resistance and beta-cell function. It is calculated from fasting plasma glucose and fasting plasma insulin concentrations. It is the most widely used surrogate measure of insulin resistance in clinical research and practice.

## Clinical Use Case
HOMA-IR is used to assess insulin resistance in patients with metabolic syndrome, obesity, prediabetes, or type 2 diabetes. It helps gauge the risk for progression to type 2 diabetes and informs the aggressiveness of lifestyle and pharmacologic interventions.

## Calculation Steps
1. Retrieve the patient's most recent fasting glucose (mg/dL) and fasting insulin (uIU/mL) from laboratory results.
2. Apply the HOMA-IR formula:
   - HOMA-IR = (Fasting Glucose [mg/dL] × Fasting Insulin [uIU/mL]) / 405
   - Note: The denominator 405 is the product of the normal fasting glucose (81 mg/dL) and normal fasting insulin (5 uIU/mL), representing the reference population.
3. If glucose is in mmol/L, use: HOMA-IR = (Fasting Glucose [mmol/L] × Fasting Insulin [uIU/mL]) / 22.5

## Interpretation
- HOMA-IR < 1.0: Optimal insulin sensitivity
- HOMA-IR 1.0–2.9: Normal insulin sensitivity (varies by population)
- HOMA-IR ≥ 2.5–3.0: Insulin resistance (threshold varies by ethnicity and study)
- HOMA-IR > 5.0: Significant/severe insulin resistance
- Higher values indicate greater insulin resistance and increased risk for metabolic complications, progression to type 2 diabetes, and cardiovascular disease.

## References
1. Matthews DR, Hosker JP, Rudenski AS, et al. Homeostasis model assessment: insulin resistance and beta-cell function from fasting plasma glucose and insulin concentrations in man. Diabetologia. 1985;28(7):412-419.
2. Wallace TM, Levy JC, Matthews DR. Use and abuse of HOMA modeling. Diabetes Care. 2004;27(6):1487-1495.

## How to Run
bash
python HOMA-IR/scripts/main.py --patient_id <PATIENT_ID>
