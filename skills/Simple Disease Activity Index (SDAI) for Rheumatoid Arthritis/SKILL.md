---
name: Simple Disease Activity Index (SDAI) for Rheumatoid Arthritis
description: Calculates the SDAI score for rheumatoid arthritis disease activity using tender joint count (28), swollen joint count (28), patient global assessment, physician global assessment, and CRP (mg/dL).
inputs:
  - name: tender_joint_count_28
    type: integer
    description: Number of tender joints out of 28 assessed joints
  - name: swollen_joint_count_28
    type: integer
    description: Number of swollen joints out of 28 assessed joints
  - name: patient_global_assessment
    type: float
    description: Patient global assessment of disease activity on a 0-10 cm VAS
  - name: physician_global_assessment
    type: float
    description: Physician/evaluator global assessment of disease activity on a 0-10 cm VAS
  - name: crp_mg_dL
    type: float
    description: C-reactive protein in mg/dL (note: if lab reports mg/L, divide by 10)
outputs:
  - name: sdai_score
    type: float
    description: The SDAI score (sum of all five components)
  - name: disease_activity_category
    type: string
    description: Classification of disease activity (Remission, Low, Moderate, High)
---

# Simple Disease Activity Index (SDAI) for Rheumatoid Arthritis

## Description
The SDAI is a validated composite measure of rheumatoid arthritis disease activity. It combines five clinical and laboratory parameters into a single score, providing a lab-inclusive snapshot that is simpler to calculate than DAS28 while still incorporating an acute-phase reactant (CRP). Unlike CDAI, SDAI includes CRP, making it sensitive to systemic inflammation.

## Clinical Use Case
SDAI is used in rheumatology practice to:
- Assess current RA disease activity level with a lab-inclusive measure
- Track treatment response over time
- Guide treat-to-target decisions
- Provide a straightforward summed index easy to calculate at each visit
- Complement DAS28 scores as a cross-check for consistency

## Calculation Steps
1. Perform a 28-joint count for tenderness (TJC28): assess bilateral shoulders, elbows, wrists, MCPs 1-5, PIPs 1-5, and knees
2. Perform a 28-joint count for swelling (SJC28): same joints as above
3. Record Patient Global Assessment (PtGA) on a 0-10 cm Visual Analog Scale
4. Record Physician/Evaluator Global Assessment (PhGA) on a 0-10 cm Visual Analog Scale
5. Obtain CRP in mg/dL (if lab reports in mg/L, divide by 10)
6. SDAI = TJC28 + SJC28 + PtGA + PhGA + CRP(mg/dL)

## Interpretation
| SDAI Score | Disease Activity Category |
|------------|--------------------------|
| ≤ 3.3      | Remission                |
| 3.4 – 11.0 | Low Disease Activity     |
| 11.1 – 26.0| Moderate Disease Activity|
| > 26.0     | High Disease Activity    |

## References
- Smolen JS, Breedveld FC, Schiff MH, et al. A simplified disease activity index for rheumatoid arthritis for use in clinical practice. Rheumatology (Oxford). 2003;42(2):244-257.
- Aletaha D, Smolen JS. The Simplified Disease Activity Index (SDAI) and Clinical Disease Activity Index (CDAI) to monitor patients in standard clinical care. Best Pract Res Clin Rheumatol. 2007;21(4):663-675.
- Aletaha D, Nell VP, Stamm T, et al. Acute phase reactants add little to composite disease activity indices for rheumatoid arthritis: validation of a clinical activity score. Arthritis Res Ther. 2005;7(4):R796-R806.

## How to Run
bash
python "Simple Disease Activity Index (SDAI) for Rheumatoid Arthritis/scripts/main.py" --patient_id <PATIENT_ID>

Optional overrides (use when values are known from clinical encounter but not in EHR):
  --pt_global <float>   Override patient global assessment (0-10 VAS)
  --ph_global <float>   Override physician/evaluator global assessment (0-10 VAS)
  --crp <float>         Override CRP value in mg/L (script converts to mg/dL)

Example:
bash
python "Simple Disease Activity Index (SDAI) for Rheumatoid Arthritis/scripts/main.py" --patient_id P000674 --pt_global 6.5 --ph_global 5.0 --crp 8