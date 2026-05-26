---
name: Vancouver Chest Pain Rule
description: Identifies chest pain patients who are low risk for major adverse cardiac events and safe for early discharge from the emergency department.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: ecg_abnormal
    type: boolean
    description: Whether the initial ECG is abnormal (ST elevation, ST depression >0.5mm, Q waves, LVH, paced rhythm, or LBBB)
  - name: troponin_positive_2h
    type: boolean
    description: Whether the 2-hour troponin is positive (above the 99th percentile upper reference limit)
  - name: prior_acs_or_nitrate
    type: boolean
    description: Whether the patient has a prior history of ACS or nitrate use
  - name: age_50_or_above
    type: boolean
    description: Whether the patient is aged 50 or above
  - name: low_risk
    type: boolean
    description: Whether the patient is classified as low risk for adverse cardiac events and eligible for early discharge
---

# Vancouver Chest Pain Rule

## Description
The Vancouver Chest Pain Rule is a clinical decision rule that identifies emergency department patients with chest pain who are at very low risk for major adverse cardiac events (MACE) and are safe for early discharge without further provocative testing.

## Clinical Use Case
This rule should be applied to patients presenting to the emergency department with chest pain suggestive of possible acute coronary syndrome. It is used at the 2-hour mark after presentation, after the initial ECG and 2-hour troponin results are available, to determine which patients can be safely discharged without further cardiac testing.

## Calculation Steps

### Step One — Exclusion Criteria (must ALL be absent for low risk)
1. **Abnormal initial ECG**: ST elevation, ST depression >0.5mm, Q waves, LVH, paced rhythm, or LBBB
2. **Positive troponin at 2 hours**: Troponin value above the 99th percentile upper reference limit
3. **Prior ACS or nitrate use**: History of prior acute coronary syndrome or current/recent nitrate use

If ANY of these are present, the patient does NOT qualify for early discharge.

### Step Two — Pain Reproducibility
If the patient passes Step One (all exclusion criteria absent):
- If pain is reproducible by palpation → LOW RISK (safe for discharge without further testing)

### Step Three — Age and Radiation (if pain NOT reproducible)
If pain is not reproducible:
- Age <50 AND pain does NOT radiate to neck, jaw, or left arm → LOW RISK (safe for discharge without further testing)
- Otherwise → NOT low risk (requires further evaluation)

## Interpretation
- **Low Risk**: Patient can be considered for discharge from the ED without further provocative testing for ACS. Sensitivity >99% for 30-day MACE.
- **Not Low Risk**: Patient should be managed per usual chest pain protocols, including consideration of aspirin, nitroglycerin, serial EKGs, and biomarkers.

## How to Run

python "Vancouver Chest Pain Rule/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Scheuermeyer FX, et al. The Vancouver Chest Pain Rule. CMAJ. 2008.
- Scheuermeyer FX, et al. The new Vancouver Chest Pain Rule using troponin as the only biomarker. Acad Emerg Med. 2014.