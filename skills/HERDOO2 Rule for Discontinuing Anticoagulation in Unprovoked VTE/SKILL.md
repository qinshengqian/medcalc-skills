---
name: HERDOO2 Rule for Discontinuing Anticoagulation in Unprovoked VTE
description: Identifies low-risk women with unprovoked VTE who can safely discontinue anticoagulation treatment.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: herdoo2_score
    type: integer
    description: Total HERDOO2 score (0-4)
  - name: risk_category
    type: string
    description: "Low risk (score 0-1): can safely discontinue anticoagulation; High risk (score ≥2): continue anticoagulation"
  - name: recurrence_risk
    type: string
    description: Estimated risk of recurrent major VTE per 100 patient-years
---

# HERDOO2 Rule for Discontinuing Anticoagulation in Unprovoked VTE

## Description
The HERDOO2 rule is a prospectively validated clinical decision rule used to identify low-risk women who can safely discontinue anticoagulants after completing 5-12 months of treatment for a first unprovoked VTE. The rule assigns points based on four clinical criteria.

## Clinical Use Case
Use in women ≥18 years old with unprovoked VTE who have completed 5-12 months of anticoagulation. Do not use in patients with any of the following at the time of VTE diagnosis: leg fracture, lower-extremity plaster cast, immobilization >3 days, general anesthesia <3 months before, or cancer diagnosis within 5 years.

## Calculation Steps
1. **Post-thrombotic signs** (Hyperpigmentation, edema, or redness in either leg): +1 point if present
2. **D-dimer level** ≥250 µg/L FEU (while on anticoagulation): +1 point if elevated
3. **BMI** ≥30 kg/m²: +1 point if obese
4. **Age** ≥65 years: +1 point if older

## Interpretation
| Score | Risk Category | Recurrence Risk | Recommendation |
|-------|--------------|-----------------|----------------|
| 0-1   | Low risk     | ~3% per 100 patient-years | Can safely discontinue oral anticoagulation after discussion with patient |
| ≥2    | High risk    | Higher recurrence risk | Continue anticoagulation |

**Important:** Men with unprovoked VTE should continue anticoagulation indefinitely (per the HERDOO2 validation studies, all men are considered high risk).

## References
- Rodger MA, et al. Validating the HERDOO2 rule to guide treatment duration for women with unprovoked venous thromboembolism. BMJ. 2017;356:j1065.
- Rodger MA, et al. "HERDOO2" clinical decision rule to guide duration of anticoagulation for women with unprovoked venous thromboembolism. Thromb Res. 2018;164:56-61.

## How to Run
bash
python "HERDOO2 Rule for Discontinuing Anticoagulation in Unprovoked VTE/scripts/main.py" --patient_id <PATIENT_ID>
