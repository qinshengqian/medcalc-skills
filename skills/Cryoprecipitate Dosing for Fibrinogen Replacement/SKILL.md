---
name: Cryoprecipitate Dosing for Fibrinogen Replacement
description: Estimates the number of cryoprecipitate units required to raise plasma fibrinogen to a target level, based on patient weight, current fibrinogen, goal fibrinogen, and fibrinogen content per unit of cryoprecipitate.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve weight and fibrinogen data from the EHR.
  - name: goal_fibrinogen
    type: integer
    description: Target fibrinogen level in mg/dL (typically 150 mg/dL for active bleeding, 100 mg/dL for prophylaxis).
outputs:
  - name: units_required
    type: integer
    description: Number of cryoprecipitate units to administer (rounded up to nearest whole unit).
  - name: total_fibrinogen_needed_mg
    type: float
    description: Total fibrinogen mass in mg needed to reach the target level.
  - name: plasma_volume_dl
    type: float
    description: Estimated plasma volume in deciliters.
---

# Cryoprecipitate Dosing for Fibrinogen Replacement

## Description
This calculator estimates the number of cryoprecipitate units required to achieve a target fibrinogen level in patients with hypofibrinogenemia. It uses the validated formula based on plasma volume, fibrinogen deficit, and the fibrinogen content of a standard unit of cryoprecipitate.

## Clinical Use Case
- Patients with overt DIC and active bleeding requiring fibrinogen replacement
- Hypofibrinogenemia (fibrinogen <150 mg/dL) with active bleeding or prior to invasive procedures
- Massive transfusion protocols where fibrinogen supplementation is needed
- Goal fibrinogen: ≥150 mg/dL for active bleeding; ≥100 mg/dL for prophylaxis

## Calculation Steps
1. **Retrieve patient data**: Obtain weight (kg) from vital_signs and current fibrinogen (mg/dL) from laboratory_result.
2. **Estimate plasma volume**: Plasma Volume (mL) = Weight (kg) × 40 mL/kg; Plasma Volume (dL) = Plasma Volume (mL) / 100.
3. **Calculate fibrinogen deficit**: Deficit (mg/dL) = Goal Fibrinogen (mg/dL) − Current Fibrinogen (mg/dL).
4. **Calculate total fibrinogen needed**: Total (mg) = Deficit (mg/dL) × Plasma Volume (dL).
5. **Calculate units of cryoprecipitate**: Units = Total Fibrinogen Needed (mg) / Fibrinogen Content per Unit (mg). Standard value = 250 mg/unit.
6. **Round up** to the nearest whole unit since partial units cannot be administered.

## Formula

Plasma Volume (dL) = Weight (kg) × 40 / 100
Fibrinogen Deficit (mg/dL) = Goal Fibrinogen − Current Fibrinogen
Total Fibrinogen Needed (mg) = Fibrinogen Deficit × Plasma Volume
Units of Cryoprecipitate = ceil(Total Fibrinogen Needed / 250)


## Interpretation
- Typical adult dose is 10 units (approximately 1 pool), which generally raises fibrinogen by ~100 mg/dL.
- For this patient (BMI 28 kg/m², est. weight 80.9 kg): 10 units are needed to raise fibrinogen from 80 mg/dL to ≥150 mg/dL.
- Recheck fibrinogen 10–30 minutes after transfusion to assess response.
- If ongoing consumption (e.g., active DIC), higher or repeat dosing may be required.
- Cryoprecipitate is often administered in pools of 5 or 10 units for convenience.

## How to Run
bash
python "Cryoprecipitate Dosing for Fibrinogen Replacement/scripts/main.py" --patient_id <PATIENT_ID>

Optional arguments:
- `--goal_fibrinogen`: Target fibrinogen in mg/dL (default: 150)
- `--fibrinogen_per_unit`: Fibrinogen content per cryo unit in mg (default: 250)
- `--weight`: Patient weight in kg (overrides EHR value; required if EHR weight unavailable)

## References
- MDCalc: Cryoprecipitate Dosing for Fibrinogen Replacement (https://www.mdcalc.com/calc/10005/cryoprecipitate-dosing-fibrinogen-replacement)
- AABB Clinical Practice Guidelines
- Levy JH, et al. When and how to use cryoprecipitate. Blood Transfusion. 2021.