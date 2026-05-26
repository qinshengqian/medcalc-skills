---
name: tPA (Alteplase) Dosing for Ischemic Stroke Calculator
description: Calculates the appropriate dose of intravenous alteplase (tPA) for acute ischemic stroke based on patient weight, following the standard 0.9 mg/kg protocol with 10% bolus and 90% infusion over 60 minutes, capped at maximum total dose of 90 mg.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve weight from the EHR database
outputs:
  - name: total_dose_mg
    type: float
    description: Total alteplase dose in mg (0.9 mg/kg, max 90 mg)
  - name: bolus_dose_mg
    type: float
    description: Initial IV bolus dose in mg (10% of total dose), administered over 1 minute
  - name: infusion_dose_mg
    type: float
    description: Continuous IV infusion dose in mg (90% of total dose), administered over 60 minutes
  - name: dose_capped
    type: boolean
    description: Whether the total dose was capped at the 90 mg maximum
  - name: weight_kg
    type: float
    description: Patient weight in kg used for calculation
---

# tPA (Alteplase) Dosing for Ischemic Stroke Calculator

## Description
Calculates the appropriate intravenous alteplase (tPA) dose for acute ischemic stroke treatment. Alteplase is the only FDA-approved IV thrombolytic for acute ischemic stroke when administered within 3-4.5 hours of symptom onset.

## Clinical Use Case
Used when a patient with acute ischemic stroke has been deemed eligible for intravenous thrombolysis (no contraindications) and the clinician needs to determine the correct alteplase dosing based on body weight.

## Calculation Steps
1. Obtain patient weight in kilograms
2. Calculate weight-based dose: 0.9 mg/kg
3. Apply maximum dose cap: if calculated dose > 90 mg, cap at 90 mg
4. Calculate bolus dose: 10% of total dose, administered as IV push over 1 minute
5. Calculate infusion dose: 90% of total dose, administered as continuous IV infusion over 60 minutes
6. Round doses to one decimal place for practical administration

## Dosing Protocol
- **Total dose**: 0.9 mg/kg IV (maximum 90 mg)
- **Bolus**: 10% of total dose, IV push over 1 minute
- **Infusion**: Remaining 90% of total dose, continuous IV over 60 minutes

## Interpretation
- The total dose must not exceed 90 mg regardless of patient weight
- The bolus should be administered immediately, followed by the infusion
- Monitor patient closely during and after infusion for hemorrhagic complications
- Note the time of bolus administration as the start of treatment

## References
- NINDS tPA Stroke Study Group. Tissue plasminogen activator for acute ischemic stroke. N Engl J Med. 1995;333(24):1581-1587.
- AHA/ASA Guidelines for the Early Management of Patients With Acute Ischemic Stroke (2019)

## How to Run
bash
python "tPA (Alteplase) Dosing for Ischemic Stroke/scripts/main.py" --patient_id <PATIENT_ID>
