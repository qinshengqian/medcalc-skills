---
name: Body Fluid Balance Calculator by Inputs and Outputs
description: Comprehensive fluid and sodium balance calculator that integrates IV fluid intake with sodium content, urine electrolyte losses, insensible losses, and projects sodium correction trajectory using the Adrogué-Madias equation for safe management of dysnatremias.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve data from the EHR
outputs:
  - name: total_intake_ml
    type: float
    description: Total fluid intake in milliliters
  - name: total_output_ml
    type: float
    description: Total fluid output in milliliters
  - name: net_balance_ml
    type: float
    description: Net fluid balance in milliliters (intake - output)
  - name: net_balance_per_kg
    type: float
    description: Net fluid balance per kilogram of body weight
  - name: sodium_balance_meq
    type: float
    description: Net sodium balance in milliequivalents (sodium in - sodium out)
  - name: projected_na_change
    type: float
    description: Projected change in serum sodium from each infusion using Adrogué-Madias equation
  - name: safe_correction_trajectory
    type: string
    description: Assessment of whether sodium correction rate stays within safe limits
  - name: interpretation
    type: string
    description: Clinical interpretation of the fluid and sodium balance
---

# Body Fluid Balance Calculator by Inputs and Outputs

## Description
This calculator provides a comprehensive assessment of fluid and sodium balance for critically ill patients with dysnatremias. It integrates:
- Volume balance (intake vs. output including insensible losses)
- Sodium balance (sodium delivered by each IV fluid vs. sodium lost in urine and other outputs)
- Adrogué-Madias equation to project the effect of each infusion on serum sodium
- Safety assessment for sodium correction rate (max 10 mEq/L/day for hypernatremia)
- Integration with corrected sodium for hyperglycemia and free water deficit

## Clinical Use Case
- Managing HHS or DKA patients with complex fluid and electrolyte derangements
- Assessing whether current IV fluid plan maintains safe sodium correction trajectory
- Evaluating the sodium load from bicarbonate therapy in the context of overall sodium balance
- Determining if free water replacement keeps pace with ongoing urine losses
- Integrating renal potassium handling (TTKG) and acid-base status into fluid strategy

## Calculation Steps
1. Retrieve vital signs (intake, output, urine, weight) from vital_signs table
2. Retrieve IV fluid orders from order_inpatient table
3. Retrieve laboratory values (Na, K, Cl, glucose, BUN, HCO3, urine electrolytes) from laboratory_result table
4. Calculate corrected sodium for hyperglycemia: Na_corrected = Na_measured + 1.6 × (glucose - 100) / 100
5. Calculate TBW = fraction × weight (0.5 for elderly male, 0.55 for elderly female, 0.6 for young male)
6. Calculate free water deficit = TBW × (Na_corrected / 140 - 1)
7. For each IV infusion, determine sodium content and calculate ΔNa using Adrogué-Madias: ΔNa = (V × (Na_inf + K_inf - Na_serum)) / (TBW + V)
8. Estimate urine sodium and potassium losses from urine electrolytes and urine output
9. Calculate net sodium balance = sodium infused - sodium lost in urine
10. Project cumulative sodium change and assess against safe correction rate (≤10 mEq/L/day)
11. Assess net fluid balance with and without insensible losses

## Sodium Content of Common IV Fluids
- 0.9% NaCl (NS): 154 mEq/L Na, 154 mEq/L Cl
- 0.45% NaCl (1/2 NS): 77 mEq/L Na, 77 mEq/L Cl
- D5W: 0 mEq/L Na
- Lactated Ringer's: 130 mEq/L Na, 4 mEq/L K
- 3% NaCl: 513 mEq/L Na
- NaHCO3 100 mEq in 1L D5W: 100 mEq Na per liter

## Adrogué-Madias Equation
ΔNa = V_infused × (Na_infused + K_infused - Na_current) / (TBW + V_infused)

Where:
- V_infused = volume of infusate in liters
- Na_infused = sodium concentration of infusate (mEq/L)
- K_infused = potassium concentration of infusate (mEq/L)
- Na_current = current serum sodium (use corrected Na for hyperglycemia)
- TBW = total body water in liters

## Interpretation
- **Positive balance (> +500 mL):** Suggests fluid retention/overload
- **Mildly positive (0 to +500 mL):** Within acceptable range for most ICU patients
- **Near-neutral (-200 to 0 mL):** Essentially balanced
- **Mildly negative (-200 to -500 mL):** Generally acceptable; mild diuresis
- **Moderately negative (-500 to -1000 mL):** May indicate developing hypovolemia
- **Severely negative (< -1000 mL):** Significant fluid deficit; high risk for hypernatremia
- **Net sodium balance:** Positive = sodium loading; Negative = sodium wasting
- **Sodium correction rate:** ≤10 mEq/L/day safe for hypernatremia; ≤8-10 mEq/L/day for hyponatremia

## Insensible Loss Estimation
- Default: 800 mL/day for critically ill patients
- Adjust upward for: fever (~100 mL/°C above 37°C), tachypnea, open wounds, burns
- Adjust downward for: ventilated patients (humidified circuit reduces losses)

## References
- Adrogué HJ, Madias NE. Hyponatremia. N Engl J Med. 2000;342(21):1581-1589.
- Adrogué HJ, Madias NE. Hypernatremia. N Engl J Med. 2000;342(20):1493-1499.
- Kitabchi AE, et al. Hyperglycemic crises in adult patients with diabetes. Diabetes Care. 2009;32(7):1335-1343.
- Surviving Sepsis Campaign guidelines for fluid management

## How to Run
bash
python "Body Fluid Balance Calculator by Inputs and Outputs/scripts/main.py" --patient_id <PATIENT_ID>
