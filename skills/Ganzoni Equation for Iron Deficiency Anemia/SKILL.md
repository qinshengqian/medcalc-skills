---
name: Ganzoni Equation for Iron Deficiency Anemia
description: Calculates total iron deficit for iron deficiency anemia repletion using the Ganzoni equation, accounting for hemoglobin deficit and iron stores.
inputs:
  - name: weight_kg
    type: float
    description: Patient body weight in kilograms
  - name: actual_hb
    type: float
    description: Current hemoglobin level in g/dL
  - name: gender
    type: string
    description: Patient gender (Male or Female), used to determine target hemoglobin
  - name: target_hb
    type: float
    description: Optional target hemoglobin in g/dL (overrides gender-based default of 14 for females, 15 for males). Use for conditions like sickle cell disease where lower targets are clinically appropriate.
outputs:
  - name: total_iron_deficit_mg
    type: float
    description: Total iron deficit in milligrams
  - name: hb_deficit
    type: float
    description: Difference between target and actual hemoglobin in g/dL
  - name: iron_for_hb_repletion
    type: float
    description: Iron needed to replenish hemoglobin in mg
  - name: iron_stores
    type: integer
    description: Iron stores replenishment amount in mg (500 mg)
---

# Ganzoni Equation for Iron Deficiency Anemia

## Description
The Ganzoni equation calculates the total iron deficit in patients with iron deficiency anemia. It accounts for both the iron needed to restore hemoglobin to target levels and the iron needed to replenish depleted iron stores.

## Clinical Use Case
Used to determine the total dose of intravenous iron required for repletion in patients with confirmed iron deficiency anemia. This is particularly useful when planning parenteral iron therapy, as it provides a precise calculation of the total iron deficit that needs to be replaced.

## Calculation Steps
1. Determine target hemoglobin: 14 g/dL for women, 15 g/dL for men
2. Calculate hemoglobin deficit: Target Hb - Actual Hb (g/dL)
3. Calculate iron needed for hemoglobin repletion: Weight (kg) × Hb deficit × 2.4
4. Add iron stores: 500 mg (standard replenishment for adults)
5. Total Iron Deficit = Iron for Hb repletion + Iron stores

### Formula
**Total Iron Deficit (mg) = Weight (kg) × [Target Hb - Actual Hb (g/dL)] × 2.4 + 500**

Where:
- 2.4 = factor accounting for iron content per unit of hemoglobin and estimated blood volume
- 500 mg = estimated iron stores to replenish

## Interpretation
- The total iron deficit represents the cumulative amount of elemental iron needed for full repletion
- This dose is typically administered intravenously in divided doses or as a single infusion depending on the IV iron preparation used
- Clinical monitoring of hemoglobin and iron studies should follow repletion to assess response

## References
- Ganzoni AM. [Intravenous iron-dextran: therapeutic and experimental possibilities]. Schweiz Med Wochenschr. 1970;100(7):301-303.
- MDCalc - Ganzoni Equation for Iron Deficiency Anemia

## How to Run
bash
python "Ganzoni Equation for Iron Deficiency Anemia/scripts/main.py" --patient_id <PATIENT_ID>
python "Ganzoni Equation for Iron Deficiency Anemia/scripts/main.py" --patient_id <PATIENT_ID> --target_hb 10.0
