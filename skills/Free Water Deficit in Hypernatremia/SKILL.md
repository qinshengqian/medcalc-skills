---
name: Free Water Deficit in Hypernatremia
description: Calculates the free water deficit in patients with hypernatremia, accounting for total body water based on age and sex, with sodium correction for hyperglycemia.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: corrected_sodium
    type: float
    description: Sodium corrected for hyperglycemia (mEq/L)
  - name: tbw
    type: float
    description: Total body water (L)
  - name: free_water_deficit_L
    type: float
    description: Free water deficit in liters
  - name: free_water_deficit_mL
    type: float
    description: Free water deficit in milliliters
  - name: replacement_first_24h_mL
    type: float
    description: Recommended free water replacement in first 24 hours (mL)
  - name: replacement_next_24h_mL
    type: float
    description: Recommended free water replacement in next 24-48 hours (mL)
---

# Free Water Deficit in Hypernatremia

## Description
Calculates the free water deficit in hypernatremic patients using the corrected sodium (adjusted for hyperglycemia). This is critical for planning safe fluid replacement in conditions like HHS (Hyperosmolar Hyperglycemic State).

## Clinical Use Case
Used when a patient presents with hypernatremia (often unmasked after correcting sodium for hyperglycemia in HHS) to determine the volume of free water needed to restore sodium to normal levels. Essential for planning fluid resuscitation in ICU settings.

## Calculation Steps

1. **Retrieve Most Recent Lab Values**: Sodium and glucose are fetched using the most recent (not earliest) laboratory values to reflect current clinical status.
2. **Correct Sodium for Hyperglycemia**: If glucose > 100 mg/dL, corrected Na = measured Na + 1.6 × ((glucose - 100) / 100)
3. **Determine Dosing Weight for Obese Patients**: If BMI > 30 or actual weight > 130% IBW, use Adjusted Body Weight (AdjBW = IBW + 0.4 × (actual weight - IBW)) in the Watson formula. This avoids overestimating TBW in obese patients where adipose tissue has much lower water content (~10-15%) than lean tissue (~70-75%).
4. **Estimate Total Body Water (TBW)**:
   - **Pediatric Patients (age < 18)** — fraction of body weight:
     - Neonate (0–1 mo): 0.75 × weight (kg)
     - Infant (1–12 mo): 0.70 × weight (kg)
     - Child 1–5 yr: 0.65 × weight (kg)
     - Child 6–12 yr: 0.60 × weight (kg)
     - Adolescent 13–17 (male): 0.55 × weight (kg)
     - Adolescent 13–17 (female): 0.50 × weight (kg)
   - **Adults (age ≥ 18): Watson Formula** (when height and age are available):
     - Male: TBW = 2.447 - 0.09156 × age + 0.1074 × height(cm) + 0.3362 × dosing_weight(kg)
     - Female: TBW = -2.097 + 0.1069 × height(cm) + 0.2466 × dosing_weight(kg)
     - Note: For obese patients (BMI > 30), dosing_weight = AdjBW; otherwise dosing_weight = actual weight
   - **Adult Fallback: Age/Sex fraction** (when height unavailable):
     - Elderly male (≥65): 0.5 × weight (kg)
     - Elderly female (≥65): 0.45 × weight (kg)
     - Young male (<65): 0.6 × weight (kg)
     - Young female (<65): 0.5 × weight (kg)
5. **Calculate Free Water Deficit**: FWD = TBW × (corrected_Na / 140 - 1)
6. **Replacement Strategy**:
   - Replace half the deficit in the first 24 hours
   - Replace the remaining half over the next 24-48 hours
   - Maximum safe sodium correction: ≤10 mEq/L per 24 hours
   - Target rate: ~0.5 mEq/L/hr

## Interpretation
- A free water deficit indicates pure water loss exceeding solute loss
- In HHS, the corrected sodium often reveals true hypernatremia masked by glucose-induced dilutional hyponatremia
- Overly rapid correction risks cerebral edema; must correct gradually
- Free water can be replaced via D5W, enteral water, or a mix depending on concurrent volume status

## References
- Adrogué HJ, Madias NE. Hypernatremia. N Engl J Med. 2000;342(20):1493-1499.
- Kitabchi AE, et al. Hyperglycemic crises in adult patients with diabetes. Diabetes Care. 2009;32(7):1335-1343.

## How to Run
bash
python "Free Water Deficit in Hypernatremia/scripts/main.py" --patient_id <PATIENT_ID>
