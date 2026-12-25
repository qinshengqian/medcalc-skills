---
name: AWOL Score for Delirium
description: Predicts risk of delirium during hospitalization using Age, ability to spell "World" backward, Orientation, and nursing illness severity Level.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query EHR data
outputs:
  - name: awol_score
    type: integer
    description: Total AWOL score (0-4), where higher scores indicate greater delirium risk
  - name: risk_level
    type: string
    description: Risk stratification based on score (0=low, 1=moderate, ≥2=high)
---

# AWOL Score for Delirium

## Description
The AWOL Score is a validated delirium prediction rule designed to be used by nurses at the time of hospital admission. It stratifies medical patients' risk for developing delirium during their hospital stay using four easily assessed components: **A**ge, ability to spell **W**orld backward, **O**rientation, and nursing **L**evel of illness severity.

## Clinical Use Case
This calculator is used at hospital admission to identify patients at high risk for delirium, enabling early implementation of delirium prevention measures (e.g., mobility protocols, sleep hygiene, orientation strategies, lighter sedation targets). It is particularly useful in elderly patients, those with substance use history, and those admitted to intensive care settings.

## Calculation Steps
The AWOL Score assigns points as follows:

1. **Age (A)**: ≥80 years = +1; <80 years = 0
2. **Spells "World" backward (W)**: Unable = +1; Able = 0
3. **Orientation (O)**: Disoriented (to city, state, county, hospital name, or floor) = +1; Oriented = 0
4. **Nursing illness severity (L)**: Moderately ill / Severely ill / Moribund = +1; Not ill / Mildly ill = 0

Total score ranges from 0 to 4.

## Interpretation
- **Score 0**: Low risk — routine care
- **Score 1**: Moderate risk — enhanced awareness and standard precautions
- **Score ≥2**: High risk — implement delirium prevention measures (non-pharmacologic interventions, lighter sedation strategy, frequent reorientation, early mobility, avoid deliriogenic medications)

## How to Run
bash
python "AWOL Score for Delirium/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Douglas VC, et al. The AWOL tool: derivation and validation of a delirium prediction rule. J Hosp Med. 2013;8(9):493-498.
- Brown EG, et al. The AWOL delirium risk-stratification score in clinical practice. J Am Geriatr Soc. 2017.
- MDCalc: https://www.mdcalc.com/calc/10090/awol-score-delirium