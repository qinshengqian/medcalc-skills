---
name: Canadian C-Spine Rule
description: Clinical decision rule to determine the need for radiography in alert, stable trauma patients with potential cervical spine injury.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: high_risk_factors
    type: string
    description: List of positive high-risk factors found
  - name: low_risk_factors
    type: string
    description: List of positive low-risk factors found (if Step 1 is negative)
  - name: rom_assessment
    type: string
    description: Range of motion assessment result (if Step 2 is reached)
  - name: recommendation
    type: string
    description: Final recommendation - 'Imaging Required' or 'No Imaging Required'
  - name: step_reached
    type: integer
    description: The step at which the decision was made (1, 2, or 3)
---

# Canadian C-Spine Rule

## Description
The Canadian C-Spine Rule is a clinical decision rule developed to help clinicians determine which alert, stable trauma patients require radiographic imaging of the cervical spine. It uses a 3-step algorithm based on high-risk criteria, low-risk criteria, and range of motion assessment.

## Clinical Use Case
Used for alert (GCS 15) and stable trauma patients who have potential cervical spine injury based on mechanism of injury or clinical symptoms. It helps avoid unnecessary imaging in low-risk patients while ensuring high-risk patients are not missed.

## Calculation Steps

### Step 1: High-Risk Factors (Mandate Radiography)
Check for any of the following:
1. **Age ≥ 65 years**
2. **Dangerous mechanism** including:
   - Fall from elevation ≥ 3 feet (1 meter) or 5 stairs
   - Axial load to head (e.g., diving, equestrian)
   - MVC > 100 km/h, rollover, or ejection
   - Motorized recreational vehicle collision
   - Bicycle collision with immovable object
3. **Paresthesias in extremities**

If ANY high-risk factor is positive → **Imaging Required** (do not proceed to Step 2)

### Step 2: Low-Risk Factors (Allow Assessment of Range of Motion)
If no high-risk factors, check for any of the following:
1. Simple rear-end MVC (excluding: pushed into oncoming traffic, hit by bus/large truck, rollover, hit by high-speed vehicle)
2. Sitting position in ED
3. Ambulatory at any time since injury
4. Delayed onset neck pain (not immediate)
5. Absence of midline C-spine tenderness

If ANY low-risk factor is present → Proceed to Step 3 (ROM assessment)
If NO low-risk factors → **Imaging Required**

### Step 3: Range of Motion Assessment
Can the patient actively rotate the neck 45° to the left AND to the right?
- **Yes** → **No Imaging Required** (cleared clinically)
- **No** → **Imaging Required**

## Interpretation
- **Imaging Required**: Patient needs cervical spine radiography/CT before clinical clearance
- **No Imaging Required**: Patient can be cleared clinically without imaging

## References
- Stiell IG, et al. The Canadian C-Spine Rule versus the NEXUS Low-Risk Criteria in Patients with Trauma. N Engl J Med. 2003;349(26):2510-2518.
- Stiell IG, et al. The Canadian Cervical Spine Radiography Rule for Alert and Stable Trauma Patients. JAMA. 2001;286(15):1841-1848.

## How to Run
bash
python Canadian\ C-Spine\ Rule/scripts/main.py --patient_id <PATIENT_ID>
