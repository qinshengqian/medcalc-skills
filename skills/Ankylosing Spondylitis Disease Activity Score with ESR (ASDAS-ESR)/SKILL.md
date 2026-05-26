---
name: Ankylosing Spondylitis Disease Activity Score with ESR (ASDAS-ESR)
description: Stratifies severity of ankylosing spondylitis (AS) using clinical and laboratory data, specifically ESR.
inputs:
  - name: back_pain
    type: float
    description: Patient-reported overall level of AS neck, back, or hip pain (0-10 scale)
  - name: morning_stiffness
    type: float
    description: Patient-reported overall level of morning stiffness from wake-up (0-10 scale)
  - name: patient_global
    type: float
    description: Patient global assessment of disease activity in the last week (0-10 scale)
  - name: peripheral_pain_swelling
    type: float
    description: Patient-reported overall level of pain/swelling in joints other than neck, back, or hips (0-10 scale)
  - name: esr
    type: float
    description: Erythrocyte sedimentation rate in mm/hr
outputs:
  - name: asdas_esr
    type: float
    description: ASDAS-ESR score indicating disease activity level
---

# Ankylosing Spondylitis Disease Activity Score with ESR (ASDAS-ESR)

## Description
The ASDAS-ESR is a composite index that quantifies disease activity in axial spondyloarthritis (axSpA) by combining patient-reported outcomes with the acute-phase reactant ESR (erythrocyte sedimentation rate). It provides an objective, validated measure of disease activity that is more discriminative than patient-reported measures alone.

## Clinical Use Case
Used in rheumatology to assess and monitor disease activity in patients with ankylosing spondylitis / axial spondyloarthritis. Helps guide treatment decisions, including initiation or switching of biologic therapies (e.g., TNF inhibitors).

## Calculation Steps
1. Collect four patient-reported measures on a 0-10 NRS (Numeric Rating Scale):
   - Back pain: overall level of AS neck, back, or hip pain
   - Morning stiffness: overall level of morning stiffness from wake-up
   - Patient global: how active was spondylitis on average during the last week
   - Peripheral pain/swelling: overall level of pain/swelling in joints other than neck, back, or hips
2. Obtain ESR value in mm/hr from laboratory results
3. Apply the formula:
   ASDAS-ESR = 0.12 × back_pain + 0.06 × morning_stiffness + 0.11 × patient_global + 0.07 × peripheral_pain_swelling + 0.58 × ln(ESR + 1)
   Note: Some formulations use ln(ESR) directly; the original ASAS publication uses ln(ESR+1) to handle ESR=0.
4. Interpret the score using disease activity cutoffs

## Interpretation
| ASDAS-ESR Score | Disease Activity Category |
|-----------------|--------------------------|
| < 1.3           | Inactive disease         |
| ≥ 1.3 to < 2.1 | Low disease activity     |
| ≥ 2.1 to < 3.5 | High disease activity    |
| ≥ 3.5           | Very high disease activity |

Clinically important improvement: ΔASDAS ≥ 1.1
Major improvement: ΔASDAS ≥ 2.0

## References
- Lukas C, Landewé R, Sieper J, et al. Development of an ASAS-endorsed disease activity score (ASDAS) in patients with ankylosing spondylitis. Ann Rheum Dis. 2009;68(1):18-24.
- Sieper J, Rudwaleit M, Baraliakos X, et al. The Assessment of SpondyloArthritis international Society (ASAS) handbook. Ann Rheum Dis. 2009;68(Suppl 2):ii1-ii44.

## How to Run
bash
python "Ankylosing Spondylitis Disease Activity Score with ESR (ASDAS-ESR)/scripts/main.py" --patient_id <PATIENT_ID>
