---
name: Sodium Deficit in Hyponatremia
description: Calculates the sodium deficit (or excess) in patients with hyponatremia (or hypernatremia after correction), accounting for total body water based on age and sex, with sodium correction for hyperglycemia.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
  - name: target_sodium
    type: float
    description: Target sodium level in mEq/L (default 140)
outputs:
  - name: corrected_sodium
    type: float
    description: Sodium corrected for hyperglycemia (mEq/L)
  - name: tbw
    type: float
    description: Total body water (L)
  - name: sodium_deficit_mEq
    type: float
    description: Sodium deficit in mEq (negative value indicates sodium excess)
  - name: sodium_excess_mEq
    type: float
    description: Absolute sodium excess in mEq (only when deficit is negative)
  - name: isotonic_saline_volume_L
    type: float
    description: Volume of isotonic saline (154 mEq/L Na) needed to correct deficit (L)
  - name: hypertonic_saline_volume_mL
    type: float
    description: Volume of 3% hypertonic saline (513 mEq/L Na) needed to correct deficit (mL)
---

# Sodium Deficit in Hyponatremia

## Description
Calculates the total body sodium deficit (or excess) based on the difference between the target and current sodium levels, accounting for total body water. Includes sodium correction for hyperglycemia, which is critical in conditions like HHS where measured sodium may be falsely low due to glucose-induced dilutional hyponatremia.

## Clinical Use Case
Used when a patient presents with hyponatremia to determine the amount of sodium needed to restore sodium to a target level. In hyperglycemic patients (e.g., HHS), the corrected sodium may reveal the patient is actually hypernatremic — a negative deficit (sodium excess) confirms this and redirects management toward free water replacement instead of sodium supplementation.

## Calculation Steps

1. **Retrieve Most Recent Lab Values**: Sodium and glucose are fetched using the most recent laboratory values to reflect current clinical status.
2. **Correct Sodium for Hyperglycemia**: If glucose > 100 mg/dL, corrected Na = measured Na + 1.6 × ((glucose - 100) / 100)
3. **Determine Dosing Weight for Obese Patients**: If BMI > 30 or actual weight > 130% IBW, use Adjusted Body Weight (AdjBW = IBW + 0.4 × (actual weight - IBW)) in the Watson formula.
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
   - **Adult Fallback: Age/Sex fraction** (when height unavailable):
     - Elderly male (≥65): 0.5 × weight (kg)
     - Elderly female (≥65): 0.45 × weight (kg)
     - Young male (<65): 0.6 × weight (kg)
     - Young female (<65): 0.5 × weight (kg)
5. **Calculate Sodium Deficit**: Na Deficit = TBW × (Target Na - Corrected Na)
   - Positive deficit = sodium needed (hyponatremia)
   - Negative deficit = sodium excess (hypernatremia) → redirect to free water replacement
6. **Convert to Fluid Volumes** (if deficit is positive):
   - Isotonic saline (0.9% NaCl, 154 mEq/L Na): Volume = Deficit / 154
   - Hypertonic saline (3% NaCl, 513 mEq/L Na): Volume = Deficit / 513 × 1000 (in mL)
7. **Safe Correction Limits**:
   - For chronic hyponatremia: ≤8 mEq/L per 24h (≤10 mEq/L in 24h for severe symptoms)
   - For acute hyponatremia: ≤10 mEq/L per 24h
   - Overcorrection risks osmotic demyelination syndrome

## Interpretation
- A positive sodium deficit indicates the patient needs sodium supplementation
- A negative sodium deficit (sodium excess) indicates the patient is actually hypernatremic and needs free water, not sodium
- In HHS, correcting sodium for hyperglycemia often reveals hypernatremia despite a normal-appearing measured sodium
- Sodium deficit alone does not account for ongoing losses; add maintenance + replacement of ongoing losses
- For symptomatic severe hyponatremia, use hypertonic saline (3% NaCl) in small boluses

## References
- Adrogué HJ, Madias NE. Hyponatremia. N Engl J Med. 2000;342(21):1581-1589.
- Verbalis JG, et al. Diagnosis, evaluation, and treatment of hyponatremia: expert panel recommendations. Am J Med. 2013;126(10 Suppl 1):S1-42.
- Kitabchi AE, et al. Hyperglycemic crises in adult patients with diabetes. Diabetes Care. 2009;32(7):1335-1343.

## How to Run
bash
python "Sodium Deficit in Hyponatremia/scripts/main.py" --patient_id <PATIENT_ID>
