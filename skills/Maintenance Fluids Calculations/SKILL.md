---
name: Maintenance Fluids Calculations
description: Calculates maintenance fluid requirements using the Holliday-Segar method (daily volume) and the 4-2-1 rule (hourly rate), with obesity-adjusted dosing for adult ICU patients.
inputs:
  - name: patient_id
    type: string
    description: Patient ID used to retrieve weight, height, and gender from the EHR
outputs:
  - name: daily_volume_ml
    type: float
    description: Total daily maintenance fluid volume in mL
  - name: hourly_rate_ml_hr
    type: float
    description: Maintenance fluid infusion rate in mL/hr (4-2-1 rule)
  - name: daily_rate_ml_hr
    type: float
    description: Daily maintenance fluid rate in mL/hr (daily volume / 24)
  - name: weight_used
    type: string
    description: Which weight was used (Actual, AdjBW) and the rationale
---

# Maintenance Fluids Calculations

## Description
Calculates maintenance fluid requirements based on body weight using two complementary methods:
1. **Holliday-Segar Method** (daily volume): The classic approach for estimating 24-hour maintenance fluid needs.
2. **4-2-1 Rule** (hourly rate): A simplified method for calculating hourly infusion rates at the bedside.

For **obese adult patients (BMI ≥ 30)**, Adjusted Body Weight (AdjBW) is used instead of actual body weight to avoid fluid overload, consistent with ICU obesity dosing strategies.

## Clinical Use Case
Used to determine baseline fluid and electrolyte requirements for patients who are NPO or unable to maintain adequate oral hydration. Applicable to both pediatric and adult patients. Essential for planning IV fluid therapy, perioperative fluid management, PN volume budgeting, and inpatient hydration protocols.

In critically ill obese adults, using actual body weight for fluid calculations risks volume overload. AdjBW (IBW + 0.4 × [Actual Weight − IBW]) is the standard dosing weight.

## Calculation Steps

### Step 1: Determine Dosing Weight
1. Calculate BMI = weight_kg / (height_m)²
2. If BMI ≥ 30 (obese):
   - Calculate IBW using Devine formula:
     - Males: IBW = 50 + 2.3 × (height_in − 60)
     - Females: IBW = 45.5 + 2.3 × (height_in − 60)
   - Calculate AdjBW = IBW + 0.4 × (Actual Weight − IBW)
   - Use AdjBW for fluid calculations
3. If BMI < 30: Use actual body weight

### Holliday-Segar Method (Daily Volume)
- First 10 kg: 100 mL/kg/day
- Next 10 kg (10–20 kg): 50 mL/kg/day
- Each kg above 20 kg: 20 mL/kg/day
- Add all components for total daily volume
- Daily rate (mL/hr) = Daily volume / 24

### 4-2-1 Rule (Hourly Rate)
- First 10 kg: 4 mL/kg/hr
- Next 10 kg (10–20 kg): 2 mL/kg/hr
- Each kg above 20 kg: 1 mL/kg/hr
- Add all components for total hourly rate

### Electrolyte Content (Standard Maintenance)
- Sodium: 3 mEq/100 mL (approximately 30 mEq/L)
- Potassium: 2 mEq/100 mL (approximately 20 mEq/L)
- Typical solution: D5 0.45% NaCl with 20 mEq/L KCl

## Interpretation
- The Holliday-Segar and 4-2-1 methods yield approximately equivalent results
- Maintenance fluids are for ongoing baseline needs only; deficit replacement must be calculated and added separately
- For obese ICU patients, using AdjBW prevents overestimation of fluid needs
- For neonates < 14 days, adjust rates and consider glucose requirements
- Always reassess clinical status and adjust fluids accordingly
- In fluid-restricted patients, compare maintenance requirements to restriction limit to determine feasibility

## How to Run
bash
python "Maintenance Fluids Calculations/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Holliday MA, Segar WE. The maintenance need for water in parenteral fluid therapy. Pediatrics. 1957;19(5):823-832.
2. AAP Committee on Nutrition. Pediatric Nutrition Handbook. 7th ed.
3. Devine BJ. Gentamicin therapy. Drug Intell Clin Pharm. 1974;8:650-655.
4. ASPEN Board of Directors. Guidelines for the provision and assessment of nutrition support therapy in the adult critically ill patient. JPEN. 2016;40(2):159-211.