---
name: VIRSTA Score
description: Estimates risk of infective endocarditis (IE) and determines priority for echocardiography in patients with Staphylococcus aureus bacteremia.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: virsta_score
    type: integer
    description: Total VIRSTA Score (0-30)
  - name: risk_category
    type: string
    description: Risk category - 'High risk' (score >= 3) or 'Low risk' (score < 3)
---

# VIRSTA Score

## Description
The VIRSTA Score is a validated prediction score that estimates the risk of infective endocarditis (IE) in patients with Staphylococcus aureus bacteremia (SAB). It helps determine the priority and urgency for echocardiography in these patients.

## Clinical Use Case
Use this score for any patient with Staphylococcus aureus bacteremia to assess the pre-test probability of infective endocarditis and guide the urgency of echocardiographic evaluation.

## Calculation Steps
The VIRSTA Score consists of 10 variables evaluated within the first 48 hours of SAB documentation:

| Variable | Points |
|---|---|
| Cerebral or peripheral emboli | +5 |
| Meningitis | +5 |
| Permanent intracardiac device or previous IE | +4 |
| Pre-existing native valve disease | +3 |
| Intravenous drug use | +4 |
| Persistent bacteremia | +3 |
| Vertebral osteomyelitis | +2 |
| Community or non-nosocomial health care associated acquisition | +2 |
| Severe sepsis or shock | +1 |
| C-reactive protein >190 mg/L | +1 |

**Total Score** = Sum of all applicable points (range 0–30)

## Interpretation
- **High risk (score ≥3):** Urgent transesophageal echocardiography (TEE) is indicated to evaluate for infective endocarditis.
- **Low risk (score <3):** It may be appropriate to forgo TEE. Continue appropriate management for bacteremia (e.g., antibiotics, source control) and closely monitor for clinical changes. Recalculate the score if complications arise and/or repeat blood cultures are positive.

## Data Sources (EHR Tables)
The script queries the following tables for the required clinical variables:
- `diagnostic_record`: For emboli, meningitis, vertebral osteomyelitis, prior IE, valve disease, shock/sepsis diagnoses
- `admission_record`: For past medical history (valve disease, prior IE), personal history (IV drug use), present illness (community onset), physical examination (shock signs)
- `examination_report`: For imaging evidence of emboli (CT abdomen), echocardiographic findings
- `laboratory_result`: For CRP value and blood culture results (persistent bacteremia)
- `vital_signs`: For hemodynamic parameters supporting severe sepsis/shock

## How to Run
bash
python VIRSTA\ Score/scripts/main.py --patient_id <PATIENT_ID>


Example:
bash
python VIRSTA\ Score/scripts/main.py --patient_id P000471_557dcc6a


## References
- Tubiana S, Blotière PO, Hoen B, et al. The VIRSTA score, a prediction score to estimate risk of infective endocarditis and determine priority for echocardiography in patients with Staphylococcus aureus bacteremia. J Infect. 2016;72(5):544-553.
- Peinado-Acevedo JS, et al. Validation of VIRSTA and Predicting Risk of Endocarditis in Staphylococcus aureus Bacteremia. Clin Infect Dis. 2021;73(5):e1151-e1158.