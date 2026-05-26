---
name: Disease Activity Score-28 for Rheumatoid Arthritis with ESR (DAS28-ESR)
description: Calculates DAS28-ESR, a composite index measuring disease activity in rheumatoid arthritis using 28-joint tender/swollen counts, ESR, and patient global assessment.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data lookup
  - name: tjc28
    type: integer
    description: 28 tender joint count (0-28)
  - name: sjc28
    type: integer
    description: 28 swollen joint count (0-28)
  - name: pga_0_100
    type: float
    description: Patient Global Assessment on 0-100 mm VAS scale
outputs:
  - name: das28_esr
    type: float
    description: DAS28-ESR score
  - name: disease_activity_category
    type: string
    description: Classification of disease activity (Remission <2.6, Low 2.6-3.2, Moderate 3.2-5.1, High >5.1)
---

# Disease Activity Score-28 for Rheumatoid Arthritis with ESR (DAS28-ESR)

## Description
The DAS28-ESR is a validated composite measure of disease activity in rheumatoid arthritis. It combines objective joint examination findings (tender and swollen joint counts out of 28 joints), an acute-phase reactant (ESR), and the patient's global assessment of disease activity into a single continuous score.

## Clinical Use Case
Used to assess current disease activity in RA patients, guide treat-to-target strategies, and monitor treatment response. Essential for routine clinical care and clinical trials in rheumatoid arthritis.

## Calculation Steps
1. Obtain 28-joint tender joint count (TJC28): shoulders, elbows, wrists, MCPs 1-5, PIPs 1-5, knees (bilateral)
2. Obtain 28-joint swollen joint count (SJC28): same joint group
3. Obtain ESR in mm/hr from laboratory results
4. Obtain Patient Global Assessment (PGA) on 0-100 mm VAS
5. Calculate: DAS28 = 0.56 × √(TJC28) + 0.28 × √(SJC28) + 0.70 × ln(ESR) + 0.014 × PGA

## Interpretation
- DAS28 < 2.6: Remission
- DAS28 ≥ 2.6 and ≤ 3.2: Low disease activity
- DAS28 > 3.2 and ≤ 5.1: Moderate disease activity
- DAS28 > 5.1: High disease activity

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID> --tjc28 <TJC28> --sjc28 <SJC28> --pga_0_100 <PGA_0_100>


Example:
bash
python scripts/main.py --patient_id P000674_3f03f367 --tjc28 10 --sjc28 8 --pga_0_100 65


## References
- Prevoo ML, et al. Arthritis Rheum. 1995;38(1):44-48.
- van Gestel AM, et al. Rheumatology. 1998;37(4):416-424.
- Fransen J, van Riel PL. Ann Rheum Dis. 2005;64(10):1454-1458.