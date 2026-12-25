---
name: HEART Score for Major Cardiac Events
description: Calculates the HEART Score to assess the short-term risk of major adverse cardiac events (MACE) in patients presenting with chest pain.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: heart_score
    type: integer
    description: Total HEART Score (0-10)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, High)
  - name: mace_probability
    type: string
    description: Approximate probability of MACE within 6 weeks
---

# HEART Score for Major Cardiac Events

## Description
The HEART Score is a validated clinical decision tool used in the emergency department to risk-stratify patients presenting with chest pain. It helps determine the likelihood of a major adverse cardiac event (MACE) within 6 weeks, including acute myocardial infarction, need for revascularization, or cardiovascular death.

## Clinical Use Case
Use this calculator for patients presenting to the emergency department with chest pain or symptoms suggestive of acute coronary syndrome (ACS) to determine their short-term risk of MACE and guide disposition (discharge, observation, or urgent intervention).

## Calculation Steps
The HEART Score consists of 5 components, each scored 0-2:

### H - History (0-2 points)
- **0 points**: Slightly suspicious (non-specific symptoms, atypical chest pain)
- **1 point**: Moderately suspicious (mixed features, some concern for ACS)
- **2 points**: Highly suspicious (classic anginal chest pain: pressure/tightness, radiation to arm/jaw, associated with diaphoresis, nausea, or dyspnea)

### E - ECG (0-2 points)
- **0 points**: Normal ECG (no abnormalities)
- **1 point**: Non-specific ST changes, T-wave inversion, flat T-waves, or other non-ischemic abnormalities (BBB, LVH, pacemaker)
- **2 points**: Significant ST deviation ≥ 1 mm (ST elevation or depression ≥ 1 mm in ≥ 2 contiguous leads)

### A - Age (0-2 points)
- **0 points**: < 45 years
- **1 point**: 45-64 years
- **2 points**: ≥ 65 years

### R - Risk Factors (0-2 points)
Count the following risk factors: hypertension, diabetes, hypercholesterolemia/hyperlipidemia, current or recent smoking, obesity (BMI > 30), family history of CAD (first-degree relative), and history of atherosclerotic disease (prior MI, PCI, CABG, CVA, or peripheral arterial disease).
- **0 points**: No known risk factors
- **1 point**: 1-2 risk factors
- **2 points**: ≥ 3 risk factors OR history of atherosclerotic disease

### T - Troponin (0-2 points)
Based on the initial troponin at presentation, compared to the upper limit of normal (ULN):
- **0 points**: Normal (≤ ULN)
- **1 point**: 1-3x ULN
- **2 points**: > 3x ULN

## Interpretation
- **HEART Score 0-3 (Low Risk)**: ~1.7% MACE risk — Consider discharge with outpatient follow-up
- **HEART Score 4-6 (Intermediate Risk)**: ~12% MACE risk — Admit for observation, serial troponins, and possible stress testing or imaging
- **HEART Score 7-10 (High Risk)**: ~65% MACE risk — Urgent intervention, cardiology consultation, consider early invasive strategy

## References
1. Six AJ, Backus BE, Kelder JC. Chest pain in the emergency room: value of the HEART score. Neth Heart J. 2008;16(6):191-196.
2. Backus BE, Six AJ, Kelder JC, et al. A prospective validation of the HEART score for chest pain patients at the emergency department. Int J Cardiol. 2013;168(3):2153-2158.
3. Backus BE, Six AJ, Kelder JC, et al. Risk scores for patients with chest pain: evaluation in the emergency department. Curr Cardiol Rev. 2011;7(1):2-8.

## How to Run
bash
python "HEART Score for Major Cardiac Events/scripts/main.py" --patient_id <PATIENT_ID>
