---
name: YEARS Algorithm for Pulmonary Embolism (PE)
description: The YEARS algorithm is a clinical decision rule that uses 3 clinical criteria combined with D-dimer to safely rule out pulmonary embolism and reduce unnecessary CTPA imaging.
inputs:
  - name: clinical_signs_dvt
    type: boolean
    description: Whether the patient has clinical signs of deep vein thrombosis (leg swelling, pain on palpation)
  - name: hemoptysis
    type: boolean
    description: Whether the patient has hemoptysis
  - name: pe_most_likely_diagnosis
    type: boolean
    description: Whether PE is the most likely diagnosis based on clinical judgment
  - name: d_dimer
    type: float
    description: D-dimer result in ng/mL FEU
outputs:
  - name: years_score
    type: integer
    description: Total YEARS score (0-3)
  - name: d_dimer_threshold
    type: integer
    description: D-dimer threshold applied based on YEARS score (500 or 1000 ng/mL FEU)
  - name: pe_excluded
    type: boolean
    description: Whether PE can be safely excluded based on the algorithm
  - name: recommendation
    type: string
    description: Clinical recommendation (PE excluded or CTPA indicated)
---

# YEARS Algorithm for Pulmonary Embolism (PE)

## Description
The YEARS algorithm is a simplified clinical decision rule for suspected pulmonary embolism that uses only 3 clinical items combined with D-dimer testing. It was developed to safely exclude PE while reducing the need for CT pulmonary angiography (CTPA).

## Clinical Use Case
Use this algorithm in patients with suspected PE to determine whether PE can be safely excluded based on clinical assessment and D-dimer, or whether CTPA imaging is required.

## Calculation Steps

### Step 1: Assess the 3 YEARS Criteria
1. **Clinical signs of DVT** – Leg swelling or pain on palpation (1 point if present)
2. **Hemoptysis** (1 point if present)
3. **PE is most likely diagnosis** – Based on clinical gestalt (1 point if present)

### Step 2: Calculate YEARS Score
Sum the points from the 3 criteria (range: 0–3).

### Step 3: Apply D-dimer Threshold Based on Score
- **YEARS score = 0**: D-dimer threshold is **1000 ng/mL FEU**
- **YEARS score ≥ 1**: D-dimer threshold is **500 ng/mL FEU**
- **YEARS score = 3**: CTPA is indicated regardless of D-dimer result

### Step 4: Determine Recommendation
- If YEARS score = 0 and D-dimer < 1000: **PE excluded**
- If YEARS score = 1–2 and D-dimer < 500: **PE excluded**
- If D-dimer exceeds the applicable threshold: **CTPA indicated**
- If YEARS score = 3: **CTPA indicated** (regardless of D-dimer)

## Interpretation
- **PE excluded**: No further testing for PE is necessary; consider alternative diagnoses.
- **CTPA indicated**: Proceed to CT pulmonary angiography to confirm or rule out PE.

## References
- van der Hulle T, et al. Simplified diagnostic management of suspected pulmonary embolism (the YEARS study): a prospective, multicentre, cohort study. Lancet. 2017;390(10091):289-297.
- van der Hulle T, et al. Age-adjusted D-dimer cutoff for the YEARS algorithm. Thromb Res. 2018;164:40-45.

## How to Run
bash
python YEARS\ Algorithm\ for\ Pulmonary\ Embolism/scripts/main.py --patient_id <PATIENT_ID>
