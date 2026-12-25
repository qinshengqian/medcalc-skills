---
name: Severity-of-Illness Score for Toxic Epidermal Necrolysis (SCORTEN)
description: Predicts mortality in toxic epidermal necrolysis (TEN) and Stevens-Johnson syndrome (SJS) based on 7 independent risk factors.
inputs:
  - name: age
    type: integer
    description: Patient age in years (1 point if >40)
  - name: malignancy
    type: boolean
    description: Presence of known malignancy (1 point if yes)
  - name: heart_rate
    type: float
    description: Heart rate in bpm (1 point if >120)
  - name: bun
    type: float
    description: Blood Urea Nitrogen in mg/dL (1 point if >28)
  - name: glucose
    type: float
    description: Serum glucose in mg/dL (1 point if >252)
  - name: bicarbonate
    type: float
    description: Serum bicarbonate in mEq/L (1 point if <20)
  - name: epidermal_detachment_pct
    type: float
    description: Percentage of total body surface area with epidermal detachment (1 point if >10%)
outputs:
  - name: scorten_score
    type: integer
    description: Total SCORTEN score (0-7)
  - name: mortality_rate
    type: float
    description: Estimated mortality rate percentage
  - name: mortality_interpretation
    type: string
    description: Clinical interpretation of the mortality risk
---

# Severity-of-Illness Score for Toxic Epidermal Necrolysis (SCORTEN)

## Description
SCORTEN is a validated prognostic scoring system used to estimate mortality risk in patients with toxic epidermal necrolysis (TEN), Stevens-Johnson syndrome (SJS), and SJS/TEN overlap. It was originally developed by Bastuji-Garin et al. (2000) and remains the most widely used prognostic tool for these conditions.

## Clinical Use Case
SCORTEN should be calculated for any patient with suspected or confirmed SJS, TEN, or SJS/TEN overlap syndrome. It helps clinicians:
- Assess severity and prognosis
- Guide decisions regarding ICU transfer and escalation of care
- Inform discussions with patients and families
- Determine eligibility for specific therapies

The score should be calculated on admission and reassessed daily, as the percentage of epidermal detachment may increase over the first several days.

## Calculation Steps
Each of the following 7 independent risk factors is worth 1 point if present:

1. **Age >40 years** — Older age is associated with worse outcomes
2. **Malignancy** — Any known active or historical malignancy (including hematologic)
3. **Heart rate >120 bpm** — Reflects systemic severity
4. **Serum BUN >28 mg/dL** — Indicates renal impairment
5. **Serum glucose >252 mg/dL** — Indicates metabolic derangement
6. **Serum bicarbonate <20 mEq/L** — Indicates acidosis
7. **Epidermal detachment >10% BSA** — Extent of skin involvement at time of assessment

Total score = sum of all present risk factors (range 0-7).

## Interpretation

| SCORTEN Score | Mortality Rate | Interpretation |
|---------------|----------------|----------------|
| 0-1           | ~3.2%          | Low risk; standard ward care may suffice |
| 2             | ~12.1%         | Moderate risk; close monitoring required |
| 3             | ~35.3%         | High risk; consider ICU transfer and specialist intervention |
| 4             | ~58.3%         | Very high risk; ICU care essential |
| ≥5            | ~90%           | Extremely high risk; maximum supportive care warranted |

## Important Considerations
- SCORTEN tends to underestimate mortality in some populations; clinical judgment should complement scoring
- The epidermal detachment percentage should be reassessed daily as it may progress
- Early calculation may underestimate severity if the eruption is still evolving
- A low SCORTEN score does not exclude SJS/TEN — it indicates lower mortality risk, not lower diagnostic certainty

## References
1. Bastuji-Garin S, Fouchard N, Bertocchi M, Roujeau JC, Revuz J, Wolkenstein P. SCORTEN: a severity-of-illness score for toxic epidermal necrolysis. J Invest Dermatol. 2000;115(2):149-153.
2. Guegan S, Bastuji-Garin S, Poszepczynska-Guigne E, Roujeau JC, Revuz J. Performance of the SCORTEN during the first five days of hospitalization to predict the prognosis of epidermal necrolysis. J Invest Dermatol. 2006;126(2):272-276.

## How to Run

bash
python Severity-of-Illness\ Score\ for\ Toxic\ Epidermal\ Necrolysis\ \(SCORTEN\)/scripts/main.py --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for patient demographics, vital signs, and laboratory results
2. Extract SCORTEN parameters (age, malignancy, heart rate, BUN, glucose, bicarbonate)
3. Look for epidermal detachment information in diagnostic records
4. Calculate the SCORTEN score and estimated mortality
5. Output the results as JSON
