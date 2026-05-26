---
name: Troponin-only Manchester Acute Coronary Syndromes (T-MACS) Decision Aid
description: Stratifies ACS risk using a single hs-cTnT measurement combined with clinical findings to rule out or identify acute coronary syndrome in ED patients with chest pain.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: tmacs_score
    type: integer
    description: Total T-MACS score (0-7 range)
  - name: risk_category
    type: string
    description: Risk category - 'Very low risk' (score ≤0, ACS can be ruled out) or 'Not ruled out' (score >0, further evaluation needed)
---

# Troponin-only Manchester Acute Coronary Syndromes (T-MACS) Decision Aid

## Description
The T-MACS decision aid stratifies the risk of Acute Coronary Syndrome (ACS) in patients presenting to the emergency department with suspected cardiac chest pain, using a single high-sensitivity cardiac troponin T (hs-cTnT) measurement on arrival combined with clinical findings from history, examination, and ECG. It is designed to identify patients at very low risk in whom ACS can be ruled out, as well as those at higher risk who require further evaluation.

## Clinical Use Case
Use in patients ≥18 years old presenting with suspected cardiac chest pain (symptoms within the last 24 hours). This tool is especially valuable for early risk stratification when a single hs-cTnT result is available on arrival, allowing clinicians to determine whether ACS can be safely ruled out or if further workup (serial troponins, imaging, admission) is necessary.

## Calculation Steps
The T-MACS score is calculated by summing points from the following variables:

| Variable | Condition | Points |
|---|---|---|
| ECG ischemia | As determined by treating clinician (ST depression, T-wave inversion, ST elevation, LBBB with ischemic features) | +1 |
| Worsening or crescendo angina | Yes | +1 |
| Pain radiating to right arm or shoulder | Yes | +1 |
| Pain associated with vomiting | Yes | +1 |
| Sweating observed | As observed by treating clinician | +1 |
| Hypotension | SBP <100 mmHg on arrival to ED | +1 |
| hs-cTnT ≥50 ng/L | On arrival to ED | +1 |

**Maximum possible score: 7**

## Interpretation
- **Score ≤0 (Very low risk):** ACS can essentially be ruled out. In validation cohorts, this threshold identified ~40% of patients who could be safely discharged without further testing, with high sensitivity for ACS/MACE.
- **Score >0 (Not ruled out):** ACS cannot be ruled out. Further workup is recommended, including serial troponins, cardiac imaging, and possible admission for observation. Higher scores indicate greater probability of ACS.

**Important:** T-MACS is a decision aid, not a definitive test. Clinical judgment should always be used. If all components are negative, ACS can essentially be ruled out without having to calculate the score.

## Data Sources (EHR)
The following data is extracted from the EHR database:
- **patient_information**: Demographics
- **vital_signs**: Systolic blood pressure (for hypotension criterion)
- **laboratory_result**: hs-cTnT concentration on arrival
- **examination_report**: ECG findings (for acute ischemia), medical history, symptoms
- **admission_record**: Chief complaints, present illness, physical examination

## How to Run
bash
python "Troponin-only Manchester Acute Coronary Syndromes (T-MACS) Decision Aid/scripts/main.py" --patient_id <PATIENT_ID> [--troponin <VALUE_NG_L>]


Optional `--troponin` argument overrides the hs-cTnT value (in ng/L) when the lab result is not yet available in the EHR database.

Example:
bash
python "Troponin-only Manchester Acute Coronary Syndromes (T-MACS) Decision Aid/scripts/main.py" --patient_id P000006_12c20938
python "Troponin-only Manchester Acute Coronary Syndromes (T-MACS) Decision Aid/scripts/main.py" --patient_id P000006_12c20938 --troponin 52


## References
- Body R, Alghamdi A, et al. Troponin-only Manchester Acute Coronary Syndromes (T-MACS) decision aid: single biomarker re-derivation and external validation in three cohorts. Emerg Med J. 2017;34(6):349-356.
- Body R, Carley S, et al. The Manchester Acute Coronary Syndromes (MACS) decision rule for suspected cardiac chest pain: derivation and validation. Heart. 2014;100(18):1462-1468.
- MDCalc: Troponin-only Manchester Acute Coronary Syndromes (T-MACS) Decision Aid. https://www.mdcalc.com/calc/3942/troponin-manchester-acute-coronary-syndromes-t-macs-decision-aid