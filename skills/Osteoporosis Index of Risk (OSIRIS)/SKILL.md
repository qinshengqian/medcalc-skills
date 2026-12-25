---
name: Osteoporosis Index of Risk (OSIRIS)
description: Stratifies osteoporosis risk in postmenopausal women using age, weight (kg), current HRT use, and prior low-impact fracture history. Formula: OSIRIS = -0.2×age + 0.2×weight(kg) + 2(HRT) - 2(prior fracture).
inputs:
  - name: age
    type: integer
    description: Age in years
  - name: weight_kg
    type: float
    description: Body weight in kilograms
  - name: current_hrt
    type: boolean
    description: Whether the patient is currently on hormone replacement therapy
  - name: prior_low_impact_fracture
    type: boolean
    description: Whether the patient has a history of prior low-impact fracture
outputs:
  - name: osiris_score
    type: float
    description: The OSIRIS score
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, or High)
---

# Osteoporosis Index of Risk (OSIRIS)

## Description
The Osteoporosis Index of Risk (OSIRIS) is a clinical screening tool that stratifies osteoporosis risk in postmenopausal women. It uses four easily obtainable clinical variables: age, body weight, current hormone replacement therapy (HRT) use, and history of prior low-impact fracture.

## Clinical Use Case
OSIRIS is used in asymptomatic postmenopausal women to assess their risk of osteoporosis and determine whether bone densitometry (DXA) testing is warranted. It should not be relied on for men or patients at high risk for secondary osteoporosis (e.g., hyperparathyroidism, chronic corticosteroid use).

## Calculation Steps
1. Obtain the patient's age in years.
2. Obtain the patient's body weight in kilograms.
3. Determine if the patient is currently on hormone replacement therapy (HRT).
4. Determine if the patient has a history of prior low-impact fracture.
5. Calculate the OSIRIS score using the formula:
   - OSIRIS = −0.2 × Age(years) + 0.2 × Weight(kg)
   - If currently on HRT: add 2 to the score
   - If prior low-impact fracture: subtract 2 from the score
6. Classify risk based on the score:
   - Score > 1: Low risk
   - Score −3 to 1: Intermediate risk
   - Score < −3: High risk

## Interpretation
- **Low risk (Score > 1):** Bone densitometry testing may be postponed or avoided; focus on lifestyle modifications and routine monitoring.
- **Intermediate risk (Score −3 to 1):** Bone densitometry should be considered to confirm risk and initiate appropriate management strategies.
- **High risk (Score < −3):** Bone densitometry should be considered to confirm risk and initiate appropriate management strategies such as pharmacologic interventions if indicated.

## References
- Sedrine WB, Chevalley T, Rizzoli R, et al. Osteoporosis Index of Risk (OSIRIS): a simple, reliable tool for identification of women at risk of osteoporosis. Osteoporos Int. 2002;13(3):226-232.
- MDCalc: Osteoporosis Index of Risk (OSIRIS). https://www.mdcalc.com/calc/10542/osteoporosis-index-risk-osiris

## How to Run
To calculate the OSIRIS score for a specific patient, run the script with the patient ID as a command-line argument:

bash
python "Osteoporosis Index of Risk (OSIRIS)/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "Osteoporosis Index of Risk (OSIRIS)/scripts/main.py" --patient_id P000671_6beac28f


The script will automatically retrieve the patient's age, weight, HRT status, and fracture history from the EHR database (visit_inpatient, vital_signs, examination_report, diagnostic_record, and admission_record tables) and compute the OSIRIS score and risk category.