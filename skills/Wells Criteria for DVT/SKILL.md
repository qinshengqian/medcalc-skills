---
name: Wells' Criteria for DVT
description: Clinical prediction rule for determining the pretest probability of deep vein thrombosis (DVT) in patients with suspected lower extremity DVT.
inputs:
  - name: active_cancer
    type: boolean
    description: Active cancer (treatment within 6 months or palliative care)
  - name: paralysis_or_cast
    type: boolean
    description: Paralysis, paresis, or recent plaster cast immobilization of the lower extremities
  - name: bedridden_or_surgery
    type: boolean
    description: Recently bedridden for >3 days or major surgery within 12 weeks
  - name: localized_tenderness
    type: boolean
    description: Localized tenderness along the distribution of the deep venous system
  - name: entire_leg_swollen
    type: boolean
    description: Entire leg swollen
  - name: calf_swelling_3cm
    type: boolean
    description: Calf swelling >3 cm compared to the asymptomatic leg (measured 10 cm below tibial tuberosity)
  - name: pitting_edema
    type: boolean
    description: Pitting edema confined to the symptomatic leg
  - name: collateral_veins
    type: boolean
    description: Collateral nonvaricose superficial veins visible
  - name: previous_dvt
    type: boolean
    description: Previously documented DVT
  - name: alternative_diagnosis_likely
    type: boolean
    description: Alternative diagnosis at least as likely as DVT
outputs:
  - name: wells_score
    type: integer
    description: Total Wells' Criteria score
  - name: dvt_probability
    type: string
    description: DVT likely (score >= 2) or DVT unlikely (score < 2)
---

# Wells' Criteria for DVT

## Description
The Wells' Criteria for Deep Vein Thrombosis (DVT) is a clinical prediction rule used to estimate the pretest probability of DVT in patients presenting with signs or symptoms suggestive of lower extremity DVT. It helps guide the diagnostic workup by stratifying patients into "DVT likely" and "DVT unlikely" categories.

## Clinical Use Case
Use this calculator when evaluating a patient with suspected lower extremity DVT (e.g., unilateral leg swelling, pain, tenderness, or erythema) to determine whether the clinical probability warrants proceeding directly to compression ultrasonography or whether a D-dimer test can be used to safely rule out DVT.

## Calculation Steps
Score each of the following criteria:

| Criterion | Points |
|---|---|
| Active cancer (treatment within 6 months or palliative) | +1 |
| Paralysis, paresis, or recent plaster cast immobilization of the lower extremities | +1 |
| Recently bedridden for >3 days or major surgery within 12 weeks | +1 |
| Localized tenderness along the distribution of the deep venous system | +1 |
| Entire leg swollen | +1 |
| Calf swelling >3 cm compared to the asymptomatic leg | +1 |
| Pitting edema confined to the symptomatic leg | +1 |
| Collateral nonvaricose superficial veins visible | +1 |
| Previously documented DVT | +1 |
| Alternative diagnosis at least as likely as DVT | -2 |

Sum all points to obtain the total score.

## Interpretation
- **Score < 2**: DVT unlikely → D-dimer recommended; if D-dimer negative, DVT can be safely ruled out without ultrasound
- **Score ≥ 2**: DVT likely → Proximal vein compression ultrasound recommended regardless of D-dimer result

## References
- Wells PS, et al. Evaluation of D-dimer in the diagnosis of suspected deep-vein thrombosis. N Engl J Med. 2003;349(13):1227-1235.
- Wells PS, et al. Accuracy of clinical assessment of deep-vein thrombosis. Lancet. 1995;345(8961):1326-1330.

## How to Run
bash
python "Wells Criteria for DVT/scripts/main.py" --patient_id <PATIENT_ID>
