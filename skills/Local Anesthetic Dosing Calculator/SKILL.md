---
name: Local Anesthetic Dosing Calculator
description: Calculates maximum safe dose of local anesthetics (ropivacaine, bupivacaine, lidocaine) based on patient weight, age, renal function, and hepatic function. Applies dose reductions for elderly patients, renal impairment, and hepatic impairment.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data retrieval
  - name: anesthetic_type
    type: string
    description: Type of local anesthetic (ropivacaine, bupivacaine, lidocaine)
  - name: concentration_percent
    type: float
    description: Concentration of local anesthetic solution in percent (e.g., 0.5 for 0.5%)
  - name: with_epinephrine
    type: boolean
    description: Whether epinephrine is added to the local anesthetic
outputs:
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: standard_max_dose_mg
    type: float
    description: Standard maximum dose in mg based on weight
  - name: absolute_cap_mg
    type: float
    description: Absolute maximum dose cap in mg
  - name: age_reduction_factor
    type: float
    description: Dose reduction factor for age (1.0 = no reduction)
  - name: renal_reduction_factor
    type: float
    description: Dose reduction factor for renal impairment (1.0 = no reduction)
  - name: hepatic_reduction_factor
    type: float
    description: Dose reduction factor for hepatic impairment (1.0 = no reduction)
  - name: adjusted_max_dose_mg
    type: float
    description: Adjusted maximum dose after applying all reduction factors and caps
  - name: max_volume_ml
    type: float
    description: Maximum volume in mL based on concentration
---

# Local Anesthetic Dosing Calculator

## Description
Calculates the maximum safe dose of local anesthetics for peripheral nerve blocks, accounting for patient-specific factors including weight, age, renal function, and hepatic function.

## Clinical Use Case
Used when planning regional anesthesia (peripheral nerve blocks) to ensure local anesthetic dosing stays within safe limits and avoids systemic local anesthetic toxicity (LAST). Particularly important in patients with renal or hepatic impairment, elderly patients, and those with significant comorbidities.

## Calculation Steps

### Step 1: Standard Weight-Based Dose
Calculate the standard maximum dose based on the anesthetic type:
- **Ropivacaine**: 3 mg/kg (without epinephrine), 3.5 mg/kg (with epinephrine)
- **Bupivacaine**: 2 mg/kg (without epinephrine), 2.5 mg/kg (with epinephrine)
- **Lidocaine**: 4.5 mg/kg (without epinephrine), 7 mg/kg (with epinephrine)

### Step 2: Apply Absolute Maximum Cap
Apply the absolute maximum dose cap:
- **Ropivacaine**: 200 mg (without epinephrine), 250 mg (with epinephrine)
- **Bupivacaine**: 150 mg (without epinephrine), 200 mg (with epinephrine)
- **Lidocaine**: 300 mg (without epinephrine), 500 mg (with epinephrine)

### Step 3: Apply Age Reduction (≥65 years)
Elderly patients have reduced clearance of local anesthetics:
- Age 65-74: 20% reduction (factor = 0.80)
- Age 75-84: 30% reduction (factor = 0.70)
- Age ≥85: 40% reduction (factor = 0.60)
- Age <65: No reduction (factor = 1.0)

### Step 4: Apply Renal Impairment Reduction
While ropivacaine and bupivacaine are hepatically metabolized, their metabolites are renally cleared, and CKD patients may have altered protein binding:
- eGFR ≥60: No reduction (factor = 1.0)
- eGFR 45-59 (CKD Stage 3a): 15% reduction (factor = 0.85)
- eGFR 30-44 (CKD Stage 3b): 25% reduction (factor = 0.75)
- eGFR 15-29 (CKD Stage 4): 35% reduction (factor = 0.65)
- eGFR <15 (CKD Stage 5): 50% reduction (factor = 0.50)

### Step 5: Apply Hepatic Impairment Reduction
Local anesthetics (especially amides like ropivacaine and bupivacaine) are hepatically metabolized:
- Normal hepatic function: No reduction (factor = 1.0)
- Mild hepatic impairment: 25% reduction (factor = 0.75)
- Moderate hepatic impairment: 40% reduction (factor = 0.60)
- Severe hepatic impairment: 50% reduction (factor = 0.50)

### Step 6: Calculate Adjusted Maximum Dose
adjusted_max_dose = min(standard_weight_based_dose, absolute_cap) × age_reduction_factor × renal_reduction_factor × hepatic_reduction_factor

### Step 7: Calculate Maximum Volume
max_volume_ml = adjusted_max_dose_mg / (concentration_percent × 10)

Note: concentration_percent × 10 gives mg/mL (e.g., 0.5% = 5 mg/mL)

## Interpretation
- The adjusted maximum dose represents the safest upper limit accounting for patient-specific risk factors
- Always start with the lowest effective dose and titrate up
- Monitor for signs of LAST: perioral numbness, metallic taste, tinnitus, visual disturbances, muscle twitching, seizures, cardiovascular collapse
- Have lipid emulsion (Intralipid 20%) readily available when administering local anesthetics
- For continuous infusions, use lower rates and monitor more frequently

## How to Run
bash
python Local\ Anesthetic\ Dosing\ Calculator/scripts/main.py --patient_id <PATIENT_ID> --anesthetic ropivacaine --concentration 0.5


Optional arguments:
- `--anesthetic`: Type of local anesthetic (ropivacaine, bupivacaine, lidocaine). Default: ropivacaine
- `--concentration`: Concentration in percent (e.g., 0.5 for 0.5%). Default: 0.5
- `--epinephrine`: Flag to indicate epinephrine is added

## How to Run

bash
python "Local Anesthetic Dosing Calculator/scripts/main.py" --patient_id <PATIENT_ID>


### Optional Arguments
- `--anesthetic_type`: Type of local anesthetic (ropivacaine, bupivacaine, lidocaine). Default: ropivacaine
- `--concentration`: Concentration in percent (e.g., 0.5 for 0.5%). Default: 0.5
- `--with_epinephrine`: Whether epinephrine is added (true/false). Default: false

### Example
bash
python "Local Anesthetic Dosing Calculator/scripts/main.py" --patient_id P000421_928f42d0 --anesthetic_type ropivacaine --concentration 0.5 --with_epinephrine false


## References
- ASRA (American Society of Regional Anesthesia and Pain Medicine) Guidelines
- Neal JM, et al. ASRA Practice Advisory on Local Anesthetic Systemic Toxicity. Reg Anesth Pain Med. 2018.
- Weinberg GL. Treatment of Local Anesthetic Systemic Toxicity (LAST). Reg Anesth Pain Med. 2010.
- Ropivacaine (Naropin) Prescribing Information
- Butterwick RF, et al. Local anesthetic dosing in renal impairment. Br J Anaesth. 2019.
