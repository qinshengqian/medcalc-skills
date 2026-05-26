---
name: Sickle Cell RBC Exchange Volume
description: Estimates the volume of donor RBCs needed for automated RBC exchange transfusion in patients with sickle cell disease, using the Nadler formula for blood volume and the standard exchange fraction formula.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
  - name: sex
    type: string
    description: Patient sex (Male/Female), retrieved from patient_information table
  - name: weight_kg
    type: float
    description: Patient weight in kg, retrieved from vital_signs table
  - name: height_cm
    type: float
    description: Patient height in cm, retrieved from vital_signs table
  - name: patient_hematocrit
    type: float
    description: Current patient hematocrit (%), retrieved from laboratory_result table
  - name: hbs_initial
    type: float
    description: Initial HbS fraction (%), retrieved from laboratory_result table
  - name: hbs_goal
    type: float
    description: Target post-exchange HbS fraction (%), default 30%
  - name: donor_rbc_hematocrit
    type: float
    description: Hematocrit of transfused donor RBCs (%), default 80% for adsol-preserved packed RBCs
outputs:
  - name: total_blood_volume_ml
    type: float
    description: Estimated total blood volume in mL (Nadler formula)
  - name: patient_rbc_volume_ml
    type: float
    description: Patient's red blood cell volume in mL
  - name: fraction_replace
    type: float
    description: Fraction of patient RBCs that must be replaced
  - name: donor_rbc_volume_ml
    type: float
    description: Required donor RBC volume in mL
  - name: estimated_units
    type: integer
    description: Estimated number of RBC units to order (each ~350 mL)
---

# Sickle Cell RBC Exchange Volume

## Description
Estimates the volume of donor red blood cells (RBCs) required for automated RBC exchange transfusion in patients with sickle cell disease. This calculator uses the Nadler formula to estimate total blood volume based on patient sex, height, and weight, then calculates the fraction of RBCs that must be replaced to achieve a target HbS level.

## Clinical Use Case
Used when planning an automated red cell exchange (erythrocytapheresis) for patients with sickle cell disease who have acute complications (e.g., acute chest syndrome, stroke, priapism) or require chronic maintenance transfusion therapy. The goal is to reduce the HbS fraction to a safer level (typically ≤30%) while maintaining adequate total hemoglobin and avoiding hyperviscosity.

## Calculation Steps

1. **Calculate Total Blood Volume (TBV)** using the Nadler formula:
   - Males: TBV (L) = 0.3669 × height³ (m) + 0.03219 × weight (kg) + 0.6041
   - Females: TBV (L) = 0.3561 × height³ (m) + 0.03308 × weight (kg) + 0.1833
   - Convert to mL: TBV (mL) = TBV (L) × 1000

2. **Calculate Patient RBC Volume**:
   - RBCV (mL) = TBV (mL) × (patient hematocrit / 100)

3. **Calculate Fraction of RBCs to Replace**:
   - Fraction = (HbS_initial - HbS_goal) / HbS_initial

4. **Calculate Donor RBC Volume Required**:
   - Donor RBC Volume (mL) = Fraction × RBCV (mL) × (100 / donor_RBC_hematocrit)

5. **Estimate RBC Units**:
   - Units = ceil(Donor RBC Volume / 350) where 350 mL approximates one unit of packed RBCs

## Interpretation
- The calculated donor RBC volume represents the minimum volume of donor red cells needed for the exchange procedure.
- Device manufacturers may provide separate calculations for their specific apheresis platforms.
- Adjustments to the patient's hematocrit may require alterations to these calculations.
- A target HbS of ≤30% is standard for acute complications; chronic maintenance may target ≤30-40%.
- Post-exchange hemoglobin should not exceed 10-11 g/dL to avoid hyperviscosity in sickle cell patients.

## References
- MDCalc: Sickle Cell RBC Exchange Volume (https://www.mdcalc.com/calc/4066/sickle-cell-rbc-exchange-volume)
- Nadler SB, Hidalgo JU, Bloch T. Prediction of blood volume in normal human adults. Surgery. 1962;51(2):224-232.
- Mandal S, Maiti S, Mandal J. Automated red cell exchange: a simplified formula for how much blood to exchange. Transfus Apher Sci. 2014;50(1):107-108.

## How to Run
bash
python "Sickle Cell RBC Exchange Volume/scripts/main.py" --patient_id <PATIENT_ID>


Optional arguments:
- `--hbs_goal`: Target HbS percentage (default: 30)
- `--donor_hct`: Hematocrit of donor RBCs (default: 80)