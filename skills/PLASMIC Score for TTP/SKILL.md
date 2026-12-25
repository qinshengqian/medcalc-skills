---
name: PLASMIC Score for TTP
description: Predicts likelihood of severe ADAMTS13 deficiency in adults with suspected thrombotic thrombocytopenic purpura (TTP)
inputs:
  - name: platelet_count
    type: float
    description: Platelet count in x10^9/L
  - name: hemolysis
    type: boolean
    description: Evidence of hemolysis (reticulocyte count >2.5%, haptoglobin undetectable, or indirect bilirubin >2.0 mg/dL)
  - name: active_cancer
    type: boolean
    description: Treated for cancer within the past year
  - name: transplant_history
    type: boolean
    description: History of solid-organ or stem-cell transplant
  - name: mcv
    type: float
    description: Mean corpuscular volume in fL
  - name: inr
    type: float
    description: International Normalized Ratio
  - name: creatinine
    type: float
    description: Creatinine in mg/dL
outputs:
  - name: plasmic_score
    type: integer
    description: Total PLASMIC score (0-7)
  - name: risk_category
    type: string
    description: Risk category (Low ≤4, Intermediate 5, High ≥6)
---

# PLASMIC Score for TTP

## Description
The PLASMIC Score is a validated clinical prediction rule that estimates the likelihood of severe ADAMTS13 deficiency (<15% activity) in hospitalized adult inpatients with suspected thrombotic thrombocytopenic purpura (TTP). It helps clinicians rapidly identify patients who may benefit from early initiation of plasma exchange while awaiting ADAMTS13 testing results.

## Clinical Use Case
Use in hospitalized adult inpatients with suspected TTP who present with thrombocytopenia and microangiopathic hemolytic anemia. Do NOT use in patients who have already undergone plasma exchange. The score helps differentiate TTP from other causes of thrombotic microangiopathy such as DIC, HIT, or hemolytic uremic syndrome.

## Calculation Steps
Score each of the 7 criteria:

| Criterion | Condition | Points |
|-----------|-----------|--------|
| **P**latelet count | <30 x10^9/L | +1 |
| **L**aboratory hemolysis | Reticulocyte >2.5%, haptoglobin undetectable, or indirect bilirubin >2.0 mg/dL | +1 |
| **A**ctive cancer | Treated for cancer within past year | 0 (absence = +1) |
| **M**ean corpuscular volume | MCV <90 fL | +1 |
| **I**NR | <1.5 | +1 |
| **C**reatinine | <2.0 mg/dL | +1 |
| **C**onstitution (transplant) | History of solid-organ or stem-cell transplant | 0 (absence = +1) |

**Note:** Active cancer and transplant history are negative predictors (their ABSENCE earns 1 point each).

## Interpretation
- **Low risk (score 0–4):** Low probability of severe ADAMTS13 deficiency. Consider alternative diagnoses (e.g., DIC, HIT, HUS). Plasma exchange unlikely needed.
- **Intermediate risk (score 5):** Moderate probability. Send ADAMTS13 testing, maintain close observation, obtain expert consultation, consider plasma exchange if no other cause identified.
- **High risk (score 6–7):** High probability of severe ADAMTS13 deficiency. Send for ADAMTS13 testing, obtain expert consultation, initiate immediate plasma exchange.

## How to Run
bash
python PLASMIC\ Score\ for\ TTP/scripts/main.py --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's lab results (platelet count, INR, creatinine, MCV, hemolysis markers) and medical history (cancer, transplant)
2. Apply the PLASMIC scoring criteria
3. Output the total score, risk category, and per-criterion breakdown

## References
- Bendapudi PK, Hurwitz S, Fry A, et al. Derivation and external validation of the PLASMIC score for rapid assessment of adults with thrombotic microangiopathies: a cohort study. Lancet Haematol. 2017;4(4):e157-e164.
- Li A, Khalighi PR, Wu Q, et al. External validation of the PLASMIC score: A clinical prediction tool for thrombotic thrombocytopenic purpura diagnosis and treatment. J Thromb Haemost. 2018;16(1):164-169.