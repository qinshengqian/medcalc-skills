---
name: Blood volume estimation in obesity
description: Estimates total blood volume using Nadler's formula, which is more accurate than simple weight-based estimates in obese patients. Also calculates BMI and compares Nadler-based vs standard weight-based estimates to highlight the overestimation that occurs with the latter in obesity.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve sex, height, and weight from the EHR database.
outputs:
  - name: total_blood_volume_L
    type: float
    description: Estimated total blood volume in liters using Nadler's formula.
  - name: bmi
    type: float
    description: Body Mass Index (kg/m²), used to assess obesity status.
  - name: standard_estimate_L
    type: float
    description: Blood volume estimate using standard weight-based formula (70 mL/kg for males, 65 mL/kg for females).
  - name: overestimation_L
    type: float
    description: Difference between standard weight-based estimate and Nadler estimate, showing how much the standard method overestimates in obese patients.
---

# Blood Volume Estimation in Obesity

## Description
Estimates total blood volume (TBV) using Nadler's formula, which accounts for both height and weight. This is particularly important in obese patients, where simple weight-based estimates (e.g., 70 mL/kg for males, 65 mL/kg for females) significantly overestimate blood volume because adipose tissue is substantially less vascularized than lean tissue.

## Clinical Use Case
- Guiding transfusion thresholds and resuscitation targets in obese trauma or surgical patients
- Estimating allowable blood loss before reaching critical thresholds
- Determining appropriate volumes for massive transfusion protocol (MTP) packs
- Calculating circulating volume for drug dosing or fluid management

## Calculation Steps

1. **Retrieve patient data**: Sex, height (cm), and weight (kg) from the EHR database (vital_signs or anesthesia_record tables).
2. **Calculate BMI**: BMI = weight(kg) / height(m)²
3. **Apply Nadler's formula**:
   - Males: TBV (L) = 0.3669 × H³ + 0.03219 × W + 0.6041
   - Females: TBV (L) = 0.3561 × H³ + 0.03308 × W + 0.1833
   - Where H = height in meters, W = weight in kilograms
4. **Calculate standard weight-based estimate** for comparison:
   - Males: 70 mL/kg × weight
   - Females: 65 mL/kg × weight
5. **Compute overestimation**: Standard estimate − Nadler estimate, highlighting the error from using simple weight-based formulas in obese patients.

## Interpretation
- **Nadler's formula** is preferred in obese patients because it accounts for the nonlinear relationship between body size and blood volume.
- The **standard weight-based method** (70 or 65 mL/kg) overestimates blood volume in obese patients, as it does not distinguish between lean and adipose tissue.
- In obese patients, the overestimation can be clinically significant (often 1–2+ liters), leading to excessively high transfusion thresholds if used uncritically.
- BMI ≥ 30 kg/m² defines obesity; the higher the BMI, the greater the discrepancy between the two methods.

## How to Run
bash
python Blood\ volume\ estimation\ in\ obesity/scripts/main.py --patient_id <PATIENT_ID>


## References
- Nadler SB, Hidalgo JH, Bloch T. Prediction of blood volume in normal human adults. Surgery. 1962;51(2):224-232.
- Sharma R, Sharma S. Physiology, Blood Volume. StatPearls [Internet]. 2023.
- MDCalc: Blood Volume Calculation. https://www.mdcalc.com/calc/4065/blood-volume-calculation