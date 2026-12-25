---
name: Blood Volume Calculation
description: Calculates estimated total blood volume (TBV) using the Nadler formula with obesity correction via the Lemmens-Bernstein-Brodsky BSA-based formula, and Maximum Allowable Blood Loss (MABL) using the Bourke logarithmic formula with actual patient hematocrit.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve sex, height, weight, and lab results from the EHR.
outputs:
  - name: total_blood_volume_ml
    type: float
    description: Estimated total blood volume in milliliters (obesity-adjusted when BMI >= 30).
  - name: blood_volume_per_kg
    type: float
    description: Blood volume normalized to actual body weight (mL/kg).
  - name: rbc_volume_ml
    type: float
    description: Estimated red blood cell volume in milliliters based on actual hematocrit.
  - name: plasma_volume_ml
    type: float
    description: Estimated plasma volume in milliliters based on actual hematocrit.
  - name: mabl_ml
    type: float
    description: Maximum Allowable Blood Loss in milliliters using the Bourke logarithmic formula.
  - name: bmi
    type: float
    description: Body Mass Index (kg/m^2).
---

# Blood Volume Calculation

## Description
Calculates estimated total blood volume (TBV) using the **Nadler formula**, with **obesity adjustment via the Lemmens-Bernstein-Brodsky BSA-based formula** when BMI >= 30. Also computes **Maximum Allowable Blood Loss (MABL)** using the **Bourke logarithmic formula**, incorporating the patient's actual hematocrit from laboratory results.

## Clinical Use Case
Essential for perioperative blood loss management, massive transfusion planning, and determining allowable blood loss thresholds. Particularly critical in trauma and hemorrhagic shock where understanding total blood volume guides transfusion ratios and resuscitation endpoints. The obesity adjustment is vital because standard formulas overestimate blood volume in obese patients since adipose tissue is relatively avascular.

## Calculation Steps

### Step 1: Retrieve Patient Data
- Obtain sex, height (cm), and weight (kg) from the EHR (vital_signs and patient_information tables).
- Obtain the most recent hemoglobin and hematocrit from the laboratory_result table.
- Calculate BMI = weight(kg) / height(m)^2.
- Calculate BSA using Du Bois formula: BSA = 0.007184 x height(cm)^0.725 x weight(kg)^0.425

### Step 2: Apply the Nadler Formula (Standard)
- **Males:** BV (mL) = (0.3669 x H^3 + 0.03219 x W + 0.6041) x 1000
- **Females:** BV (mL) = (0.3561 x H^3 + 0.03308 x W + 0.1833) x 1000
Where H = height in meters, W = actual body weight in kg.

### Step 3: Obesity Adjustment (Lemmens BSA-based Formula) — Applied when BMI >= 30
- BV (mL) = BSA x k
- Where k = 2530 for males, 2370 for females (Lemmens et al. 2006)
- BSA is calculated using the Du Bois formula
- This is the preferred estimate for obese patients as it accounts for the lower vascular density of adipose tissue.
- Nadler with total body weight overestimates blood volume in obesity.

### Step 4: Derive Component Volumes
- Use actual hematocrit from lab results (or estimate from hemoglobin: Hct ~ Hb x 3 / 100, or sex-specific average if unavailable).
- RBC Volume = TBV x Hct
- Plasma Volume = TBV x (1 - Hct)

### Step 5: Maximum Allowable Blood Loss (MABL)
Using the **Bourke logarithmic formula** (accounts for ongoing hemodilution during hemorrhage):
- MABL = EBV x ln(Hct_initial / Hct_target)
- Where EBV = estimated blood volume, Hct_initial = current hematocrit, Hct_target = transfusion trigger hematocrit (default 0.21 for unstable trauma patients).
- Also compute the simple linear formula for comparison: MABL_simple = EBV x (Hct_i - Hct_f) / Hct_i

## Interpretation
- Normal blood volume: ~70 mL/kg (males), ~65 mL/kg (females) — based on lean body mass
- Obese patients: typically lower mL/kg effective BV due to lower vascularization of adipose tissue
- In hemorrhagic shock, loss of >30% TBV (Class III-IV) requires massive transfusion
- Loss of >40% TBV is immediately life-threatening
- MABL represents the volume of blood that can be lost before reaching the transfusion trigger hematocrit
- Bourke formula gives a lower (more conservative) MABL than the simple linear formula

## References
- Nadler SB, Hidalgo JU, Bloch T. Prediction of blood volume in normal human adults. Surgery. 1962;51(2):224-232.
- Lemmens HJ, Bernstein DP, Brodsky JB. Estimating blood volume in obese and morbidly obese patients. Obes Surg. 2006;16(6):773-776.
- Bourke DL, Smith TC. Estimating allowable hemodilution. Anesthesiology. 1974;41(6):609-612.
- American College of Surgeons Committee on Trauma. ATLS Advanced Trauma Life Support Student Course Manual. 10th ed. 2018.

## How to Run
bash
python "Blood Volume Calculation/scripts/main.py" --patient_id <PATIENT_ID>