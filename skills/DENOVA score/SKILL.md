---
name: DENOVA score
description: Determines the need for echocardiographic investigation for infective endocarditis in patients with monomicrobial Enterococcus faecalis bacteremia.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: denova_score
    type: integer
    description: Total DENOVA score (0-6)
  - name: echo_indicated
    type: boolean
    description: Whether echocardiography is indicated (score ≥ 3)
  - name: duration_symptoms_ge_7
    type: integer
    description: Duration of symptoms ≥ 7 days (0 or 1)
  - name: embolization
    type: integer
    description: Evidence of embolization (0 or 1)
  - name: positive_cultures_ge_2
    type: integer
    description: Number of positive blood cultures ≥ 2 (0 or 1)
  - name: origin_unknown
    type: integer
    description: Origin of infection unknown (0 or 1)
  - name: valve_disease
    type: integer
    description: Pre-existing valve disease (0 or 1)
  - name: murmur
    type: integer
    description: New murmur on auscultation (0 or 1)
---

# DENOVA Score

## Description
The DENOVA score is a clinical decision tool designed to identify patients with monomicrobial Enterococcus faecalis bacteremia (MEFsB) who are at high risk for infective endocarditis (IE) and would benefit from echocardiography. It helps clinicians avoid unnecessary diagnostic tests in low-risk patients while ensuring high-risk patients receive appropriate cardiac imaging.

## Clinical Use Case
This score should be applied to patients with monomicrobial Enterococcus faecalis bacteremia to determine whether echocardiographic investigation (TTE or TEE) is warranted. A score of ≥ 3 indicates high risk for IE and supports proceeding with echocardiography.

## Calculation Steps
The DENOVA score consists of 6 binary criteria, each worth 1 point:

| Criterion | Description | Points |
|-----------|-------------|--------|
| **D**uration of symptoms | Symptoms ≥ 7 days | 1 |
| **E**mbolization | Clinical or imaging evidence of embolic events | 1 |
| **N**umber of positive cultures | ≥ 2 positive blood culture sets | 1 |
| **O**rigin of infection unknown | No identifiable primary source of bacteremia | 1 |
| **V**alve disease | Pre-existing valvular heart disease | 1 |
| **A**uscultation of murmur | New cardiac murmur on physical examination | 1 |

Total score = sum of all criteria (range 0–6)

## Interpretation
- **Score ≥ 3**: High risk for infective endocarditis; echocardiography is strongly recommended. The score has 100% sensitivity and 83% specificity at this threshold.
- **Score < 3**: Low risk for infective endocarditis; echocardiography may not be necessary, but clinical judgment should still guide decision-making.

## Data Sources
The following EHR tables are queried to compute the score:
- `admission_record` – symptom duration and clinical history
- `examination_report` – echocardiography findings, murmur documentation, valve disease
- `diagnostic_record` – diagnoses including valve disease, embolization, infection source
- `laboratory_result` – blood culture results and counts
- `patient_information` – patient demographics

## How to Run
bash
python DENOVA\ score/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Berge A, Krantz A, Östlund H, et al. The DENOVA score efficiently identifies patients with monomicrobial Enterococcus faecalis bacteremia where echocardiography is not necessary. Infection. 2019;47:45-50. doi:10.1007/s15010-018-1208-3
2. Danneels P, Chabrun F, Picard L, et al. Enterococcus faecalis endocarditis risk assessment in patients with bacteremia: External validation of the DENOVA score. J Infect. 2023;87(5):e143-e146. doi:10.1016/j.jinf.2023.09.001