---
name: PRIEST COVID-19 Clinical Severity Score
description: Predicts adverse outcome in adults presenting to ED with suspected COVID-19 using NEWS2 components plus age, sex, and performance status.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database
outputs:
  - name: priest_score
    type: integer
    description: Total PRIEST COVID-19 Clinical Severity Score (0-26)
  - name: risk_category
    type: string
    description: Interpretation of the score in terms of adverse outcome risk
---

# PRIEST COVID-19 Clinical Severity Score

## Description
The PRIEST (Pandemic Respiratory Infection Emergency System Triage) COVID-19 Clinical Severity Score predicts adverse outcome (death, ICU admission, or need for mechanical ventilation) in adults presenting to the Emergency Department with suspected COVID-19. It is essentially a modified NEWS2 score that incorporates age, sex, and performance status.

## Clinical Use Case
This score is used at the time of initial ED presentation to triage patients with suspected COVID-19 and predict their risk of clinical deterioration. It helps clinicians decide on the level of care needed (ICU vs. monitored floor vs. discharge) and informs discussions about goals of care.

## Calculation Steps
The PRIEST score sums points from the following components:

| Parameter | Value | Points |
|---|---|---|
| **Sex** | Female | 0 |
| | Male | +1 |
| **Age** | 16-49 | 0 |
| | 50-65 | +2 |
| | 66-80 | +3 |
| | >80 | +4 |
| **Respiratory Rate** (breaths/min) | 12-20 | 0 |
| | 9-11 | +1 |
| | 21-24 | +2 |
| | ≤8 or ≥25 | +3 |
| **Oxygen Saturation** | >95% | 0 |
| | 94-95% | +1 |
| | 92-93% | +2 |
| | <92% or ≤91% | +3 |
| **Heart Rate** (beats/min) | 51-90 | 0 |
| | 41-50 | +1 |
| | 91-110 | +1 |
| | 111-130 | +2 |
| | ≤40 or ≥131 | +3 |
| **Systolic BP** (mmHg) | 111-219 | 0 |
| | 101-110 | +1 |
| | 91-100 | +2 |
| | ≤90 or ≥220 | +3 |
| **Temperature** (°C) | 36.1-38.0 | 0 |
| | 35.1-36.0 | +1 |
| | 38.1-39.0 | +1 |
| | ≥39.1 | +2 |
| | ≤35.0 | +3 |
| **Alertness** | Alert | 0 |
| | Confused or not alert | +3 |
| **Inspired Oxygen** | Air | 0 |
| | Supplemental oxygen | +2 |
| **Performance Status** | Unrestricted normal activity | 0 |
| | Limited strenuous activity, can do light activity | +1 |
| | Limited activity, can self-care | +2 |
| | Limited self-care | +3 |
| | Bed/chair bound, no self-care | +4 |

## Interpretation
- **Score 0-4**: Low risk of adverse outcome; may be suitable for discharge with self-monitoring instructions
- **Score 5-7**: Moderate risk; consider admission and closer monitoring
- **Score 8-10**: High risk; likely requires inpatient admission with close monitoring; consider ICU consultation
- **Score ≥11**: Very high risk; ICU admission strongly recommended; high probability of mechanical ventilation or mortality

## Data Sources (EHR)
- **patient_information**: gender, birth_date (to calculate age)
- **vital_signs**: respiratory rate (breathe), heart_rate/pulse, systolic_pressure, temperature
- **admission_record**: SpO2 (from intact_physical_examination), alertness (from physical_examination), inspired oxygen (from document_content/intact_physical_examination), performance status (from personal_history)

## How to Run
bash
python "PRIEST COVID-19 Clinical Severity Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Goodacre S, Thomas B, Lee E, et al. Derivation and validation of a clinical severity score for acutely ill adults with suspected COVID-19: the PRIEST COVID-19 study. *Emerg Med J*. 2021;38(6):407-414. doi:10.1136/emermed-2020-210836
- MDCalc: https://www.mdcalc.com/calc/10369/priest-covid-19-clinical-severity-score