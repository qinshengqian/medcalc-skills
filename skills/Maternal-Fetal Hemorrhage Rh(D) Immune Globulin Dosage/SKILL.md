---
name: Maternal-Fetal Hemorrhage Rh(D) Immune Globulin Dosage
description: Calculates the volume of fetomaternal hemorrhage from Kleihauer-Betke stain results and determines whether additional Rho(D) immune globulin doses are needed beyond the standard 300 mcg vial for Rh-negative mothers.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR for Rh status, weight, and KB stain results
outputs:
  - name: fmh_volume_ml
    type: float
    description: Estimated volume of fetomaternal hemorrhage in mL of fetal whole blood
  - name: total_vials
    type: integer
    description: Total number of 300 mcg Rho(D) immune globulin vials required
  - name: additional_vials_needed
    type: integer
    description: Number of additional vials needed beyond the standard first dose
  - name: total_rhogam_mcg
    type: integer
    description: Total Rho(D) immune globulin dose in micrograms
---

# Maternal-Fetal Hemorrhage Rh(D) Immune Globulin Dosage

## Description
This calculator estimates the volume of fetomaternal hemorrhage (FMH) from Kleihauer-Betke (KB) stain results and determines the appropriate dosage of Rho(D) immune globulin for Rh-negative postpartum patients. A standard 300 mcg vial of Rho(D) immune globulin covers up to 30 mL of fetal whole blood hemorrhage. When FMH exceeds this threshold, additional vials are required.

## Clinical Use Case
Used for Rh-negative postpartum patients who have a positive Kleihauer-Betke stain or flow cytometry result indicating fetomaternal hemorrhage. Helps determine whether the standard single 300 mcg dose of Rho(D) immune globulin provides adequate coverage or if additional vials are needed.

## Calculation Steps
1. **Retrieve patient data**: Obtain maternal weight (kg), Rh blood type, and KB stain result (% fetal hemoglobin-positive cells) from EHR.
2. **Estimate maternal blood volume**: Use 85 mL/kg for term pregnancy (accounts for the ~40% increase in blood volume during pregnancy).
3. **Calculate FMH volume**: FMH (mL) = (% fetal cells / 100) × maternal blood volume (mL). This represents the volume of fetal whole blood in the maternal circulation.
4. **Determine Rho(D) dosage**: Each 300 mcg vial covers 30 mL of fetal whole blood. Calculate total vials = ceil(FMH / 30). The first vial is the standard postpartum dose; any additional vials are required for excess hemorrhage.
5. **Compare to standard coverage**: If FMH ≤ 30 mL, the standard single 300 mcg vial provides adequate coverage. If FMH > 30 mL, additional vials are needed.

## Interpretation
- **FMH ≤ 30 mL**: Standard single 300 mcg Rho(D) immune globulin vial provides adequate coverage. No additional doses needed.
- **FMH > 30 mL**: Additional vials required. Calculate number of additional vials and total dose. A repeat KB stain should be performed 24-48 hours after administration to confirm clearance of fetal cells.
- **Normal KB threshold**: ≤0.1% fetal RBCs is considered within normal limits for pregnancy. Values above this indicate clinically significant fetomaternal hemorrhage.

## How to Run
bash
python "Maternal-Fetal Hemorrhage Rh(D) Immune Globulin Dosage/scripts/main.py" --patient_id <PATIENT_ID>


## References
- ACOG Practice Bulletin No. 181: Prevention of Rh D Alloimmunization. Obstet Gynecol. 2017;130(2):e57-e70.
- ACOG Practice Bulletin No. 75: Invasive Prenatal Testing for Aneuploidy. Obstet Gynecol. 2020.
- Fung Kee Fung K, et al. Prevention of Rh alloimmunization. J Obstet Gynaecol Can. 2003;25(9):765-773.
- Sebring ES, Polesky HF. Fetomaternal hemorrhage: incidence, risk factors, and consequences. J Clin Apher. 1990;5(3):190-197.