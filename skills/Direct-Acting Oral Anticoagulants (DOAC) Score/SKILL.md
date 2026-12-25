---
name: Direct-Acting Oral Anticoagulants (DOAC) Score
description: Predicts bleeding risk in patients with atrial fibrillation on direct-acting oral anticoagulants (DOACs).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: doac_score
    type: integer
    description: Total DOAC Score (0-22)
  - name: risk_category
    type: string
    description: Bleeding risk category (Low to Moderate Risk / High Risk / Very High Risk)
---

# Direct-Acting Oral Anticoagulants (DOAC) Score

## Description
The DOAC Score is a clinical bleeding risk prediction tool developed and validated to personalize estimates of bleeding risk for individuals with atrial fibrillation treated with direct-acting oral anticoagulants (DOACs). It was developed by Aggarwal et al. (2023) and demonstrated superior predictive performance compared to the HAS-BLED score in validation cohorts.

## Clinical Use Case
This score is used when evaluating patients with atrial fibrillation who are on or being considered for DOAC therapy (apixaban, rivaroxaban, dabigatran, edoxaban). It helps clinicians assess and quantify the risk of major bleeding events, guiding shared decision-making about anticoagulation strategy.

## Calculation Steps
The DOAC Score incorporates the following variables:

| Variable | Criteria | Points |
|---|---|---|
| Age (years) | <65 | 0 |
| | 65-69 | +2 |
| | 70-74 | +3 |
| | 75-79 | +4 |
| | ≥80 | +5 |
| Creatinine clearance/eGFR (mL/min) | >60 | 0 |
| | 30-60 | +1 |
| | <30 | +2 |
| Underweight (BMI <18.5 kg/m²) | No | 0 |
| | Yes | +1 |
| Stroke/TIA/embolism history | No | 0 |
| | Yes | +1 |
| Diabetes | No | 0 |
| | Yes | +1 |
| Hypertension | No | 0 |
| | Yes | +1 |
| Antiplatelet use | None | 0 |
| | Aspirin | +2 |
| | Dual-antiplatelet | +3 |
| NSAID use | No | 0 |
| | Yes | +1 |
| Bleeding history | No | 0 |
| | Yes | +3 |
| Liver disease | No | 0 |
| | Yes | +2 |

**Total Score** = Sum of all component points (range 0-22)

## Interpretation

| Score Range | Risk Category |
|---|---|
| ≤7 | Low to Moderate Risk |
| 8-9 | High Risk |
| ≥10 | Very High Risk |

- A high score is not necessarily a contraindication to DOAC therapy; clinical context is key.
- Where possible, efforts should be made to address modifiable risk factors for bleeding.
- The decision to use anticoagulation therapy with a DOAC should consider multiple factors. This tool should not be the sole determinant of treatment planning.

## How to Run

python Direct-Acting Oral Anticoagulants (DOAC) Score/scripts/main.py --patient_id <PATIENT_ID>


## References
- Aggarwal R, Yeh RW, Joynt KE, et al. Development and Validation of the DOAC Score: A Novel Bleeding Risk Prediction Tool for Patients With Atrial Fibrillation on Direct-Acting Oral Anticoagulants. *Circulation*. 2023;148(13):1014-1025. doi:10.1161/CIRCULATIONAHA.123.064556
- MDCalc: Direct-Acting Oral Anticoagulants (DOAC) Score. https://www.mdcalc.com/calc/10551/direct-acting-oral-anticoagulants-doac-score