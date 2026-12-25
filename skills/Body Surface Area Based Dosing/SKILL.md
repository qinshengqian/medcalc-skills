---
name: Body Surface Area Based Dosing
description: Calculates Body Surface Area (BSA) using the Mosteller formula and computes the actual drug dose in milligrams based on a prescribed mg/m² regimen.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve height and weight from the EHR.
  - name: dose_per_m2
    type: float
    description: The prescribed drug dose in mg per square meter of BSA.
  - name: weight_override
    type: float
    description: Optional. Override weight (kg) for BSA calculation, e.g. adjusted body weight for obese patients (BMI > 30). If not provided, actual body weight from the EHR is used.
outputs:
  - name: bsa
    type: float
    description: Body Surface Area in square meters (m²)
  - name: actual_dose_mg
    type: float
    description: The calculated actual dose in milligrams (BSA × dose_per_m2)
---

# Body Surface Area Based Dosing

## Description
This calculator computes a patient's Body Surface Area (BSA) using the **Mosteller formula** and then determines the actual milligram dose of a medication based on a prescribed dose per square meter (mg/m²). BSA-based dosing is the standard approach for many chemotherapeutic agents.

## Clinical Use Case
Used when prescribing medications (especially chemotherapy agents like paclitaxel, carboplatin, etc.) that are dosed based on body surface area rather than weight alone. This ensures dosing accounts for both height and weight, providing a more accurate representation of metabolic body size.

## Calculation Steps
1. Retrieve the patient's height (cm) and weight (kg) from the EHR vital_signs table.
2. Calculate BSA using the Mosteller formula:
   - BSA (m²) = √(height(cm) × weight(kg) / 3600)
3. Multiply BSA by the prescribed dose per m²:
   - Actual Dose (mg) = BSA × dose_per_m²
4. Round the result to one decimal place for clinical use.

## Interpretation
- The BSA value represents the patient's total body surface area in square meters.
- The actual dose in mg is the amount of drug to administer, rounded appropriately for the formulation available.
- For obese patients (BMI > 30), some protocols may use adjusted body weight or cap BSA, but this calculator uses actual body weight unless otherwise specified by the treating protocol.

## How to Run
bash
python Body\ Surface\ Area\ Based\ Dosing/scripts/main.py --patient_id <PATIENT_ID> --dose_per_m2 <DOSE_PER_M2> [--weight_override <WEIGHT_KG>]


Example (actual weight):
bash
python Body\ Surface\ Area\ Based\ Dosing/scripts/main.py --patient_id P000714_806cf11c --dose_per_m2 175

Example (adjusted body weight for obese patient):
bash
python Body\ Surface\ Area\ Based\ Dosing/scripts/main.py --patient_id P000908_78d7de9f --dose_per_m2 1000 --weight_override 79.0


## References
- Mosteller RD. Simplified calculation of body-surface area. N Engl J Med. 1987 Oct 22;317(17):1098.
- Pinkel D. The use of body surface area as a criterion of drug dosage in cancer chemotherapy. Cancer Res. 1958;18(7):853-856.