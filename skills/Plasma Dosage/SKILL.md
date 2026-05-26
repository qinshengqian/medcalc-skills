---
name: Plasma Dosage
description: Calculates fresh frozen plasma (FFP) transfusion volume and unit requirements based on patient weight, indication (DIC, coagulopathy correction, procedural preparation), and clinical context including volume overload risk factors.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: indication
    type: string
    description: Clinical indication for FFP transfusion
  - name: pt_seconds
    type: float
    description: Prothrombin time in seconds
  - name: inr
    type: float
    description: International Normalized Ratio
  - name: fibrinogen_g_L
    type: float
    description: Fibrinogen level in g/L
  - name: dose_mL_kg
    type: string
    description: Recommended dose range in mL/kg
  - name: total_volume_mL
    type: string
    description: Calculated total volume range in mL
  - name: units
    type: string
    description: Estimated number of FFP units (assuming ~250 mL per unit)
  - name: clinical_notes
    type: string
    description: Clinical considerations and recommendations
---

# Plasma Dosage

## Description
Calculates the appropriate fresh frozen plasma (FFP) transfusion dosage for patients requiring coagulopathy correction, particularly in the setting of disseminated intravascular coagulation (DIC), procedural preparation, or significant bleeding with coagulation factor depletion.

## Clinical Use Case
Used when a patient has documented coagulopathy (elevated PT/INR, low fibrinogen) requiring FFP transfusion, particularly in:
- Overt DIC with coagulation factor depletion
- Preparation for invasive procedures in coagulopathic patients
- Active bleeding with prolonged PT/INR
- Massive transfusion protocols

## Calculation Steps

1. **Retrieve patient weight** from vital_signs table
2. **Retrieve coagulation parameters**: PT, INR, fibrinogen from latest laboratory results
3. **Determine dosing strategy** based on clinical indication:
   - **DIC with active bleeding or procedural need**: 15-20 mL/kg
   - **DIC with coagulopathy correction (no active bleeding)**: 10-15 mL/kg
   - **Standard coagulopathy correction**: 10-15 mL/kg
   - **Procedural preparation**: 10 mL/kg
4. **Calculate total volume**: weight (kg) × dose (mL/kg)
5. **Estimate units**: Total volume ÷ 250 mL per unit (standard FFP unit volume)
6. **Apply risk adjustments** for:
   - Elderly patients (>65 years): favor lower end of dose range
   - Renal impairment (creatinine >1.2 mg/dL): risk of volume overload, favor lower end
   - Heart failure: favor lower end, consider diuretics
   - Active bleeding: may need higher end or repeat dosing
7. **Cryoprecipitate consideration**: If fibrinogen <1.0 g/L, cryoprecipitate is more efficient than FFP for fibrinogen replacement (1 bag per 10 kg raises fibrinogen by ~0.5 g/L)

## Interpretation

- **10 mL/kg**: Conservative/low dose — appropriate for volume-sensitive patients, procedural correction
- **15 mL/kg**: Moderate dose — standard for DIC coagulopathy correction
- **20 mL/kg**: Aggressive/high dose — reserved for active major bleeding or severe coagulopathy
- **Volume per unit**: ~200-300 mL (average ~250 mL); typical adult dose is 2-6 units
- **Expected PT correction**: Each 1 mL/kg of FFP typically raises factor levels by ~1-2%; expect 2-4 unit dose to reduce PT by 2-4 seconds
- **Re-dosing**: FFP factor levels decay with half-lives of 4-72 hours (factor VII shortest at 4-6 hours); may need repeat dosing every 6-12 hours in active DIC

## Special Considerations

- **Fibrinogen-specific replacement**: If fibrinogen is critically low (<1.0 g/L), cryoprecipitate is preferred over FFP (concentrated fibrinogen, less volume). Dose: 1 bag per 10 kg body weight raises fibrinogen by approximately 0.5 g/L.
- **Volume overload risk**: In elderly patients with renal impairment or heart failure, consider smaller initial doses (10 mL/kg) with reassessment, and concomitant diuretic therapy.
- **DIC management**: FFP alone does not treat the underlying cause; source control (infection, etc.) is paramount. FFP is indicated for active bleeding or pre-procedure coagulopathy correction.
- **Argatroban interaction**: Patients on direct thrombin inhibitors will have prolonged PT/INR; do not use PT/INR to guide FFP dosing in these patients.

## How to Run

Execute the calculator from the skill root directory:

bash
python scripts/main.py --patient_id <PATIENT_ID>


Example:
bash
python scripts/main.py --patient_id P000614_6d8b96e0


The script will:
1. Query the EHR database for patient weight, coagulation labs (PT, INR, fibrinogen, platelets), creatinine, hemoglobin, and age
2. Determine the clinical indication and appropriate dosing range
3. Apply risk adjustments for age, renal impairment, and anemia
4. Calculate total FFP volume and unit requirements
5. Assess need for cryoprecipitate if fibrinogen is critically low
6. Output a comprehensive JSON result with dosage, clinical notes, and monitoring recommendations

## References
- American Association of Blood Banks (AABB) Clinical Practice Guidelines
- ISTH DIC Treatment Guidelines
- ACS TQIP Massive Transfusion Guidelines
- Transfusion Medicine Handbook, 5th Edition
