---
name: Clinical Disease Activity Index (CDAI) for Rheumatoid Arthritis
description: Calculates the CDAI score for rheumatoid arthritis disease activity using tender joint count (28), swollen joint count (28), patient global assessment, and evaluator global assessment.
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
  - name: evaluator_global_assessment
    type: float
    description: Evaluator/physician global assessment of disease activity on a 0-10 cm VAS
outputs:
  - name: cdai_score
    type: float
    description: The CDAI score (sum of all four components)
  - name: disease_activity_category
    type: string
    description: Classification of disease activity (Remission, Low, Moderate, High)
---

# Clinical Disease Activity Index (CDAI) for Rheumatoid Arthritis

## Description
The CDAI is a validated, lab-independent measure of rheumatoid arthritis disease activity. It combines four clinical parameters into a single score, making it useful for rapid bedside assessment and tracking treatment response without waiting for lab results.

## Clinical Use Case
CDAI is used in daily rheumatology practice to:
- Assess current RA disease activity level
- Track treatment response over time
- Guide treat-to-target decisions
- Provide a lab-independent snapshot (unlike DAS28 which includes ESR/CRP)

## Calculation Steps
1. Perform a 28-joint count for tenderness (TJC28): assess bilateral shoulders, elbows, wrists, MCPs 1-5, PIPs 1-5, and knees
2. Perform a 28-joint count for swelling (SJC28): same joints as above
3. Record Patient Global Assessment (PtGA) on a 0-10 cm Visual Analog Scale
4. Record Evaluator Global Assessment (EvGA) on a 0-10 cm Visual Analog Scale
5. CDAI = TJC28 + SJC28 + PtGA + EvGA

## Interpretation
| CDAI Score | Disease Activity Category |
|------------|--------------------------|
| ≤ 2.8      | Remission                |
| 2.9 – 10.0 | Low Disease Activity     |
| 10.1 – 22.0| Moderate Disease Activity|
| > 22.0     | High Disease Activity    |

## References
- Aletaha D, Smolen JS. The Simplified Disease Activity Index (SDAI) and Clinical Disease Activity Index (CDAI) to monitor patients in standard clinical care. Best Pract Res Clin Rheumatol. 2007;21(4):663-675.
- Aletaha D, Nell VP, Stamm T, et al. Acute phase reactants add little to composite disease activity indices for rheumatoid arthritis: validation of a clinical activity score. Arthritis Res Ther. 2005;7(4):R796-R806.

## How to Run
bash
python "Clinical Disease Activity Index (CDAI) for Rheumatoid Arthritis/scripts/main.py" --patient_id <PATIENT_ID>

Optional overrides (use when values are known from clinical encounter but not in EHR):
  --pt_global <float>   Override patient global assessment (0-10 VAS)
  --ev_global <float>   Override evaluator/physician global assessment (0-10 VAS)

Example:
bash
python "Clinical Disease Activity Index (CDAI) for Rheumatoid Arthritis/scripts/main.py" --patient_id P000674 --pt_global 6.5 --ev_global 5.0
