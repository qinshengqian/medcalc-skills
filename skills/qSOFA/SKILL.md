---
name: qSOFA (quick Sequential Organ Failure Assessment)
description: Bedside screening tool to identify patients with suspected infection who are at greater risk for a poor outcome outside the intensive care unit.
inputs:
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: gcs
    type: integer
    description: Glasgow Coma Scale score (3-15)
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg
outputs:
  - name: qsofa_score
    type: integer
    description: Total qSOFA score (0-3)
  - name: high_risk
    type: boolean
    description: Whether the patient meets high-risk criteria (score >= 2)
---

# qSOFA (quick Sequential Organ Failure Assessment)

## Description
The qSOFA score is a rapid bedside screening tool used to identify patients with suspected infection who are at greater risk for a poor outcome (defined as in-hospital mortality or ICU stay ≥ 3 days). It was introduced in the Sepsis-3 consensus definitions as a simple prompt that may be used by clinicians at the bedside without the need for laboratory tests.

## Clinical Use Case
qSOFA should be used as a screening tool for patients with suspected infection outside the ICU. A score of ≥ 2 should prompt the clinician to:
- Further investigate for organ dysfunction (calculate SOFA score)
- Initiate appropriate sepsis management protocols
- Consider ICU consultation or transfer
- Increase monitoring frequency

## Calculation Steps
The qSOFA score is the sum of the following three components, each worth 1 point:

| Criterion | Threshold | Points |
|-----------|-----------|--------|
| Respiratory Rate | ≥ 22 breaths/min | 1 |
| Altered Mental Status | GCS < 15 | 1 |
| Systolic Blood Pressure | ≤ 100 mmHg | 1 |

Total Score = Sum of individual component points (range: 0-3)

## Interpretation
- **Score 0-1**: Low risk. Does not meet high-risk sepsis criteria by qSOFA alone, but clinical judgment should still be applied.
- **Score ≥ 2**: High risk. The patient is at significantly increased risk of poor outcomes. This warrants:
  - Full sepsis workup and organ dysfunction assessment (SOFA score)
  - Blood cultures and lactate measurement
  - Initiation of sepsis bundle (antibiotics, fluid resuscitation)
  - Consideration of ICU-level care

## Important Notes
- qSOFA is a screening tool, NOT a diagnostic criterion for sepsis
- A low qSOFA score does not exclude sepsis or the need for urgent intervention
- Clinical judgment should always supersede scoring tools
- qSOFA is most validated in non-ICU settings

## References
1. Singer M, Deutschman CS, Seymour CW, et al. The Third International Consensus Definitions for Sepsis and Septic Shock (Sepsis-3). JAMA. 2016;315(8):801–810.
2. Seymour CW, Gesten F, Prescott HC, et al. Time to Treatment and Mortality during Mandated Emergency Care for Sepsis. N Engl J Med. 2017;376(23):2235–2244.

## How to Run
bash
python qSOFA/scripts/main.py --patient_id <PATIENT_ID>
