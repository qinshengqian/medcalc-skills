---
name: Tenecteplase (TNK) Dosing for Ischemic Stroke
description: Calculates the weight-based dose of tenecteplase for acute ischemic stroke using the standard 0.25 mg/kg dosing protocol with a maximum dose cap.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve weight from the EHR database.
outputs:
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: dose_per_kg
    type: float
    description: Tenecteplase dose per kg (0.25 mg/kg for stroke)
  - name: calculated_dose_mg
    type: float
    description: Calculated dose in mg (weight × 0.25), before maximum cap
  - name: maximum_dose_mg
    type: float
    description: Maximum allowed single dose (25 mg)
  - name: administered_dose_mg
    type: float
    description: Final dose to administer in mg (min of calculated and maximum)
  - name: dose_infraction_note
    type: string
    description: Note if the dose was capped at the maximum
---

# Tenecteplase (TNK) Dosing for Ischemic Stroke

## Description
Tenecteplase (TNK-tPA) is a genetically modified variant of alteplase with longer half-life, higher fibrin specificity, and greater resistance to PAI-1 inhibition. For acute ischemic stroke, it is administered as a single intravenous bolus, making it logistically simpler than the 1-hour alteplase infusion.

## Clinical Use Case
This calculator is used when a patient with acute ischemic stroke has been cleared for intravenous thrombolysis and tenecteplase is the chosen lytic agent. It calculates the appropriate weight-based dose to administer.

## Calculation Steps
1. Obtain the patient's weight in kilograms from the EHR (vital_signs table).
2. Multiply the weight by 0.25 mg/kg (the standard stroke dose for tenecteplase).
3. Cap the dose at a maximum of 25 mg.
4. The final administered dose = min(calculated_dose, 25 mg).

### Dosing Protocol
| Indication | Dose | Maximum | Administration |
|---|---|---|---|
| Acute Ischemic Stroke | 0.25 mg/kg | 25 mg | Single IV bolus over ~5 seconds |

**Note:** The stroke dose (0.25 mg/kg) is different from the STEMI dose (0.5 mg/kg, max 50 mg). Using the STEMI dose for stroke increases hemorrhage risk.

## Interpretation
- The calculated dose is rounded to the nearest practical dosing increment.
- If the calculated dose exceeds 25 mg, the dose is capped at 25 mg.
- Tenecteplase should be administered as a single IV bolus over approximately 5 seconds.

## References
- Campbell BCV, Mitchell PJ, Churilov L, et al. Tenecteplase versus Alteplase before Thrombectomy for Ischemic Stroke (EXTEND-IA TNK). N Engl J Med. 2018;378(16):1573-1582.
- Logallo N, Novotny V, Assmus J, et al. Tenecteplase versus Alteplase for Management of Acute Ischaemic Stroke (NOR-TEST). Lancet Neurol. 2017;16(10):781-788.
- AHA/ASA Guidelines for the Early Management of Patients With Acute Ischemic Stroke, 2019.

## How to Run
bash
python "Tenecteplase (TNK) Dosing for Ischemic Stroke/scripts/main.py" --patient_id <PATIENT_ID>
