---
name: VTE-BLEED Score
description: Assesses risk of bleeding while on anticoagulation for venous thromboembolism
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: vte_bleed_score
    type: float
    description: Total VTE-BLEED Score (range 0-9.5)
  - name: bleeding_risk
    type: string
    description: Bleeding risk category (Low if score <2, Elevated if score >=2)
---

# VTE-BLEED Score

## Description
The VTE-BLEED Score is a validated clinical prediction rule that assesses the risk of bleeding in patients receiving anticoagulation therapy for venous thromboembolism (VTE). It was developed to help clinicians stratify bleeding risk during stable anticoagulation after a first VTE event.

## Clinical Use Case
This score is used when evaluating patients who are on or being considered for anticoagulation therapy, particularly to guide decisions about:
- Intensity and duration of anticoagulation
- Need for closer monitoring
- Medication selection (e.g., DOAC versus VKA)
- Dose adjustment strategies
- Non-anticoagulant alternatives

## Calculation Steps
The VTE-BLEED Score assigns points based on the following criteria:

| Criterion | Points |
|---|---|
| Age ≥60 years | +1.5 |
| Active cancer | +2 |
| Male patient with uncontrolled hypertension (systolic ≥140 mmHg) | +1 |
| Anemia (hemoglobin below normal range) | +1.5 |
| History of bleeding | +1.5 |
| Renal dysfunction (creatinine clearance 30–60 mL/min) | +1.5 |

**Total Score** = Sum of all applicable points (range: 0–9.5)

## Interpretation

| Score | Bleeding Risk | Recommendation |
|---|---|---|
| <2 | Low | Pursue anticoagulation therapy as indicated with routine monitoring |
| ≥2 | Elevated | Consider closer monitoring, careful medication selection, dose adjustment, shorter anticoagulation duration, managing modifiable risk factors, and evaluating non-anticoagulant strategies |

## Data Sources (EHR Tables)
- **patient_information**: birth_date, gender (for age and male sex)
- **vital_signs**: systolic_pressure (for uncontrolled hypertension assessment)
- **laboratory_result**: Hemoglobin (for anemia), Creatinine (for renal function/CrCl estimation)
- **diagnostic_record**: Active cancer diagnosis, history of bleeding, hypertension diagnosis
- **admission_record**: past_medical_history (for bleeding history and comorbidities)

## References
- Klok FA, et al. Prediction of bleeding events in patients with venous thromboembolism on stable anticoagulation treatment: the VTE-BLEED score. J Thromb Haemost. 2016;14(6):1073-1079.
- MDCalc: https://www.mdcalc.com/calc/10467/vte-bleed-score

## How to Run
bash
python VTE-BLEED\ Score/scripts/main.py --patient_id <PATIENT_ID>
