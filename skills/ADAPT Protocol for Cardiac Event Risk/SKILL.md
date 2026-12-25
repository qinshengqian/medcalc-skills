---
name: ADAPT Protocol for Cardiac Event Risk
description: Assesses chest pain patients at 2 hours for risk of major cardiac event (30-day) using serial troponins, ECG, and TIMI-derived clinical features.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: abnormal_troponin_0h_or_2h
    type: boolean
    description: Whether troponin is abnormal at 0h or 2h
  - name: ischemic_ecg_changes
    type: boolean
    description: Whether ischemic changes are present on ECG
  - name: timi_derived_score
    type: integer
    description: Count of high-risk clinical features (age >=65, >=3 CAD risk factors, known CAD, aspirin use in past 7 days, severe angina)
  - name: is_low_risk
    type: boolean
    description: Whether the patient meets ADAPT low-risk criteria (troponin negative, ECG negative, TIMI-derived score < 3)
  - name: risk_category
    type: string
    description: "Low Risk" or "Not Low Risk" classification
---

# ADAPT Protocol for Cardiac Event Risk

## Description
The ADAPT (2-Hour Accelerated Diagnostic Protocol) identifies emergency department patients with possible cardiac chest pain who are at low risk for 30-day major adverse cardiac events (MACE). It combines serial troponin testing (0h and 2h), ECG assessment, and a modified TIMI Risk Score to stratify patients.

## Clinical Use Case
Used in the emergency department for patients presenting with chest pain suggestive of acute coronary syndrome. The protocol helps identify patients who may be safely discharged after a 2-hour evaluation period.

## Calculation Steps
1. **Check troponin at 0h and 2h**: Determine if either value is above the upper reference limit (abnormal)
2. **Assess ECG for ischemic changes**: Look for ST-segment depression, ST-segment elevation, T-wave inversions, or other ischemic patterns
3. **Count TIMI-derived high-risk clinical features** (excluding cardiac enzymes and ST deviation, which are already assessed above):
   - Age >= 65 years
   - >= 3 CAD risk factors (hypertension, hypercholesterolemia, diabetes, family history of CAD, current smoker)
   - Known CAD (coronary stenosis >= 50%)
   - Aspirin use in the past 7 days
   - Severe angina (>= 2 episodes in 24 hours or persisting discomfort)
4. **Determine risk category**:
   - **Low Risk**: Troponin negative at 0h AND 2h, AND no ischemic ECG changes, AND TIMI-derived score < 3 (0-0.3% 30-day MACE risk)
   - **Not Low Risk**: Fails any of the above criteria; requires continued workup with serial ECGs and biomarkers

## Interpretation
- **Low Risk**: 0-0.3% risk of major cardiac event in 30 days. Patient may be considered for discharge with close follow-up.
- **Not Low Risk**: Patient does NOT meet criteria for safe discharge. Continue serial ECGs, biomarkers, and standard chest pain protocols.

## How to Run
bash
python "ADAPT Protocol for Cardiac Event Risk/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Than M, et al. A 2-hour diagnostic protocol for possible cardiac chest pain in the emergency department: a randomized clinical trial. JAMA Intern Med. 2014;174(1):51-58.
- Than M, et al. 2-Hour Accelerated Diagnostic Protocol to Assess Patients With Chest Pain Symptoms Using Contemporary Troponins as the Only Biomarker. J Am Coll Cardiol. 2012;59(23):2091-2098.