---
name: Emergency Department Assessment of Chest Pain Score (EDACS)
description: Identifies chest pain patients with low risk of major adverse cardiac event who could be considered for early discharge with negative troponins.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: edacs_score
    type: integer
    description: The total EDACS score
  - name: risk_category
    type: string
    description: Low risk (score < -1) or Not low risk (score >= -1)
  - name: interpretation
    type: string
    description: Clinical interpretation and recommended action
---

# Emergency Department Assessment of Chest Pain Score (EDACS)

## Description
The Emergency Department Assessment of Chest Pain Score (EDACS) is a validated accelerated diagnostic protocol designed to identify patients presenting to the Emergency Department with chest pain who are at low risk for a major adverse cardiac event (MACE) and may be candidates for early discharge with negative serial troponins and close outpatient follow-up.

## Clinical Use Case
EDACS should be used for patients who:
- Are ≥18 years old with normal vital signs
- Present with chest pain consistent with ACS
- Have no ongoing chest pain or crescendo angina

It helps clinicians decide whether a patient can safely be considered for a rapid rule-out pathway or requires more aggressive workup with serial ECGs and biomarkers.

## Calculation Steps
The EDACS score is calculated as follows:

| Factor | Points |
|--------|--------|
| Age | See age-based scoring below |
| Male sex | +6 |
| Diaphoresis | +3 |
| Pain radiates to arm, shoulder, neck, or jaw | +5 |
| Pain occurred or worsened with inspiration (pleuritic) | -4 |
| Pain reproduced by palpation | -6 |

**Age-based scoring:**
- Age 18–50: -10
- Age 51–60: -6
- Age 61–70: -2
- Age 71–80: +3
- Age >80: +8

**Low-risk threshold:** EDACS score < -1 indicates low risk for MACE.

## Interpretation
- **Low Risk (score < -1):** Patient may be considered for discharge to early outpatient follow-up after negative 0-hour and 2-hour troponin testing, barring other concerning features for ACS or life-threatening causes of chest pain.
- **Not Low Risk (score >= -1):** Proceed with standard ACS rule-out protocol including serial ECGs, serial biomarkers, and further observation.

## Data Sources (EHR)
- `patient_information`: Gender and birth_date for age/sex
- `admission_record`: chief_complaints, present_illness, physical_examination for symptom extraction (diaphoresis, pain radiation, pleuritic features, reproducibility by palpation)

## How to Run
bash
python "Emergency Department Assessment of Chest Pain Score (EDACS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Than M, Flaws D, Sanders S, et al. Development and validation of the Emergency Department Assessment of Chest Pain Score and 2-hour accelerated diagnostic protocol. Emerg Med Australas. 2014;26(1):34-42.
- MD Calc: https://www.mdcalc.com/calc/1858/emergency-department-assessment-chest-pain-score-edacs