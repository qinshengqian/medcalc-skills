---
name: BALL Score for Relapsed/Refractory CLL
description: Evaluates prognosis of patients with relapsed/refractory chronic lymphocytic leukemia (R/R-CLL) on targeted therapies using the BALL (Beta-2 microglobulin, Anemia, LDH, Last therapy) score.
inputs:
  - name: beta_2_microglobulin
    type: float
    description: Serum beta-2 microglobulin level in mg/L
  - name: hemoglobin
    type: float
    description: Hemoglobin level in g/dL
  - name: gender
    type: string
    description: Patient gender (Male/Female)
  - name: ldh
    type: float
    description: Lactate dehydrogenase level in U/L
  - name: ldh_uln
    type: float
    description: Upper limit of normal for LDH in U/L
  - name: last_therapy_months
    type: float
    description: Time from initiation of last therapy in months (default 999 if unknown/none)
outputs:
  - name: ball_score
    type: integer
    description: Total BALL score (0-4)
  - name: risk_group
    type: string
    description: Risk stratification (Low/Intermediate/High)
  - name: survival_24mo
    type: string
    description: Estimated 24-month overall survival
---

# BALL Score for Relapsed/Refractory CLL

## Description
The BALL (Beta-2 microglobulin, Anemia, LDH, Last therapy) Score is a validated prognostic model for patients with relapsed or refractory chronic lymphocytic leukemia (R/R-CLL) who are receiving targeted therapies. It predicts overall survival and stratifies patients into three risk groups.

## Clinical Use Case
Used to evaluate prognosis and guide treatment decisions for patients with relapsed/refractory CLL on targeted therapies. Results may inform discussions about alternative therapeutic strategies, clinical trial enrollment, and goals of care.

## Calculation Steps
The BALL Score consists of four factors, each assigned 1 point:

1. **B**eta-2 microglobulin: B2M ≥5 mg/L → +1 point
2. **A**nemia: Hemoglobin <12 g/dL (<120 g/L) for men; <11 g/dL (<110 g/L) for women → +1 point
3. **L**DH: LDH > upper limit of normal → +1 point
4. **L**ast therapy: Time from initiation of last therapy <24 months → +1 point

Total score ranges from 0 to 4.

## Interpretation

| Score | Risk Group | 24-Month Overall Survival |
|-------|-----------|--------------------------|
| 0-1   | Low risk  | ~89.7%                   |
| 2-3   | Intermediate risk | ~63.5%            |
| 4     | High risk | ~23.0%                   |

- **Low risk (0-1):** Favorable prognosis; standard treatment approaches appropriate.
- **Intermediate risk (2-3):** Consider clinical trial enrollment and alternative therapeutic strategies.
- **High risk (4):** Poor prognosis; prioritize clinical trials and goals of care discussions.

## How to Run
bash
python "BALL Score for Relapsed/Refractory CLL/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Soumerai JD, et al. Prognostic risk score for patients with relapsed or refractory chronic lymphocytic leukemia treated with targeted therapies. Leukemia Research. 2019;80:13-19.
- MDCalc: BALL Score for Relapsed/Refractory CLL (https://www.mdcalc.com/calc/10562/ball-score-relapsed-refractory-cll)