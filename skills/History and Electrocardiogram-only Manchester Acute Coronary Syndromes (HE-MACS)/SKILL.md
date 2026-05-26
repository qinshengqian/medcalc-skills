---
name: History and Electrocardiogram-only Manchester Acute Coronary Syndromes (HE-MACS)
description: Stratifies ACS risk using only history and ECG findings (no biomarkers required), to assist in pretest probability assessment while awaiting lab results.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: he_macs_score
    type: integer
    description: Total HE-MACS score (0-15 range)
  - name: risk_category
    type: string
    description: Risk category - 'Very low risk' (score <4) or 'Not very low risk' (score >=4)
---

# History and Electrocardiogram-only Manchester Acute Coronary Syndromes (HE-MACS)

## Description
The HE-MACS decision aid stratifies the risk of Acute Coronary Syndrome (ACS) in patients presenting to the emergency department with suspected cardiac chest pain, using only history, physical examination, and ECG findings. It does not require cardiac biomarkers (troponin), making it particularly useful for early risk assessment while awaiting lab results.

## Clinical Use Case
Use in patients ≥18 years old presenting with suspected cardiac chest pain (symptoms within the last 24 hours). This tool is especially valuable when troponin results are pending and clinicians need to gauge pretest probability of ACS to determine the urgency of further workup.

## Calculation Steps
The HE-MACS score is calculated by summing points from the following variables:

| Variable | Condition | Points |
|---|---|---|
| Age | ≥65 years | +3 |
| Sex | Female | +1 |
| Sweating observed | Yes | +1 |
| Acute ECG ischemia | Yes (ST depression, T-wave inversion, ST elevation) | +3 |
| Pain radiating to right arm or shoulder | Yes | +2 |
| Vomiting associated with pain | Yes | +2 |
| Systolic BP <100 mmHg | Yes | +2 |
| Current tobacco smoker | Yes | +1 |

**Maximum possible score: 15**

## Interpretation
- **Score <4 (Very low risk):** ACS is unlikely. Consider discharge without cardiac biomarkers, with caution, and consider further investigation in an ambulatory setting. In validation cohorts, this threshold achieved 99.5% sensitivity (95% CI 97.1-100) for ACS or 30-day MACE.
- **Score ≥4 (Not very low risk):** Further workup is recommended, including cardiac biomarkers and possible admission for observation.

**Important:** HE-MACS is a decision aid, not a definitive test. Clinical judgment should always be used. The tool has not yet been externally validated in independent cohorts.

## Data Sources (EHR)
The following data is extracted from the EHR database:
- **patient_information**: Age (computed from birth_date or exam report), Sex (gender)
- **vital_signs**: Systolic blood pressure
- **examination_report**: ECG findings (for acute ischemia), medical history (for smoking, symptoms)
- **Clinical context from the presenting complaint**: Sweating, vomiting, pain radiation

## How to Run
bash
python "History and Electrocardiogram-only Manchester Acute Coronary Syndromes (HE-MACS)/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "History and Electrocardiogram-only Manchester Acute Coronary Syndromes (HE-MACS)/scripts/main.py" --patient_id P000453_f5751852


## References
- Alghamdi A, Body R, et al. Enhanced triage for patients with suspected cardiac chest pain: the History and Electrocardiogram-only Manchester Acute Coronary Syndromes (HE-MACS) decision aid. Eur Heart J Acute Cardiovasc Care. 2019;8(1):76-87.
- Body R, Alghamdi A. HE-MACS: History and ECG-only Manchester ACS decision aid. MDCalc. https://www.mdcalc.com/calc/10165/history-electrocardiogram-manchester-acute-coronary-syndromes-macs