---
name: Disease Activity Score-28 for Rheumatoid Arthritis with CRP (DAS28-CRP)
description: Calculates DAS28-CRP composite disease activity score for RA using 28-joint counts, CRP, and patient global assessment
inputs:
  - name: tender_joint_count_28
    type: integer
    description: Number of tender joints out of 28 (DIPs excluded; shoulders, elbows, wrists, MCPs 1-5, PIPs 1-5, knees)
  - name: swollen_joint_count_28
    type: integer
    description: Number of swollen joints out of 28 (same joint set as TJC28)
  - name: crp_mg_L
    type: float
    description: C-reactive protein in mg/L
  - name: patient_global_assessment_cm
    type: float
    description: Patient global assessment of disease activity on 0-10 cm VAS (converted to mm internally by ×10)
outputs:
  - name: das28_crp
    type: float
    description: DAS28-CRP score (range ~0.96–9.4)
  - name: disease_activity_category
    type: string
    description: Classification as Remission, Low, Moderate, or High disease activity
---

# Disease Activity Score-28 for Rheumatoid Arthritis with CRP (DAS28-CRP)

## Description
The DAS28-CRP is a composite index that quantifies rheumatoid arthritis disease activity using tender joint count (28 joints), swollen joint count (28 joints), C-reactive protein (CRP), and patient global assessment (GH). It is derived from the original DAS28 formula but uses CRP instead of ESR as the acute-phase reactant.

## Clinical Use Case
Used to objectively measure RA disease activity, guide treat-to-target strategies, and monitor treatment response. CRP may be preferred over ESR when ESR is confounded by age, sex, anemia, or other non-inflammatory factors.

## Calculation Steps
1. Obtain TJC28 (tender joint count out of 28 joints)
2. Obtain SJC28 (swollen joint count out of 28 joints)
3. Obtain CRP in mg/L
4. Obtain patient global assessment (GH) on a 0–100 mm VAS (if reported on 0–10 cm, multiply by 10)
5. Apply the formula:
   **DAS28-CRP = 0.56 × √(TJC28) + 0.28 × √(SJC28) + 0.36 × ln(CRP + 1) + 0.014 × GH_mm + 0.96**

## Interpretation
DAS28-CRP uses specific cut-offs that differ from DAS28-ESR (Fleischmann et al. RMD Open 2017;3:e000382):

| DAS28-CRP Score | Disease Activity |
|-----------------|-----------------|
| < 2.3           | Remission       |
| ≥ 2.3 and < 2.7 | Low             |
| ≥ 2.7 and ≤ 4.1 | Moderate        |
| > 4.1           | High            |

## How to Run
bash
python "Disease Activity Score-28 for Rheumatoid Arthritis with CRP (DAS28-CRP)/scripts/main.py" --patient_id <PATIENT_ID>


The script will automatically query the EHR database for CRP, joint counts from examination reports, and patient global assessment, then compute the DAS28-CRP score.

## References
- Wells G, et al. Validation of the 28-joint Disease Activity Score (DAS28) and European League Against Rheumatism response criteria based on C-reactive protein against disease progression in patients with rheumatoid arthritis. Ann Rheum Dis. 2009;68(6):842-847.
- Prevoo ML, et al. Modified disease activity scores that include twenty-eight-joint counts. Arthritis Rheum. 1995;38(1):44-48.
