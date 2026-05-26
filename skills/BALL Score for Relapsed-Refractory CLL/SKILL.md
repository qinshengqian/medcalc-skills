---
name: BALL Score for Relapsed/Refractory CLL
description: Evaluates prognosis of patients with relapsed/refractory chronic lymphocytic leukemia (R/R-CLL) on targeted therapies using beta-2 microglobulin, anemia, LDH, and last therapy duration.
inputs:
  - name: beta_2_microglobulin
    type: float
    description: Serum beta-2 microglobulin level in mg/L
  - name: hemoglobin
    type: float
    description: Hemoglobin level in g/dL
  - name: gender
    type: string
    description: Patient gender (Male/Female), used to determine anemia threshold
  - name: ldh
    type: float
    description: Lactate dehydrogenase level in U/L
  - name: ldh_uln
    type: float
    description: Upper limit of normal for LDH in U/L
  - name: last_therapy_months
    type: float
    description: Time from initiation of last therapy in months (default 999 if unknown/not applicable)
outputs:
  - name: ball_score
    type: integer
    description: Total BALL score (0-4)
  - name: risk_group
    type: string
    description: Risk stratification (Low/Intermediate/High)
  - name: survival_24mo
    type: string
    description: Estimated 24-month overall survival percentage
---

# BALL Score for Relapsed/Refractory CLL

## Description
The BALL (β2-microglobulin, Anemia, LDH, Last therapy) Score evaluates prognosis of patients with relapsed/refractory chronic lymphocytic leukemia (CLL) on targeted therapies. It was developed and validated to predict overall survival in R/R-CLL patients receiving targeted agents such as BTK inhibitors and BCL2 inhibitors.

## Clinical Use Case
This score is used for patients with relapsed or refractory CLL who are being considered for or are currently receiving targeted therapy. It helps clinicians:
- Estimate prognosis and expected survival
- Guide treatment and goals of care discussions
- Identify patients who may benefit from clinical trial enrollment
- Inform decisions regarding alternative therapeutic strategies

## Calculation Steps
The BALL Score consists of four factors, each assigned 1 point:

1. **B** - Beta-2 microglobulin: ≥5 mg/L → +1 point
2. **A** - Anemia: Hemoglobin <12 g/dL (<120 g/L) for men OR <11 g/dL (<110 g/L) for women → +1 point
3. **L** - LDH: LDH > upper limit of normal → +1 point
4. **L** - Last therapy: Time from initiation of last therapy <24 months → +1 point

Total score ranges from 0 to 4.

## Interpretation
| Score | Risk Group | 24-Month Overall Survival |
|-------|-----------|--------------------------|
| 0     | Low       | 89.7%                    |
| 1     | Low       | 89.7%                    |
| 2     | Intermediate | 63.5%                 |
| 3     | Intermediate | 63.5%                 |
| 4     | High      | 23.0%                    |

- **Low risk (0-1)**: Favorable prognosis with high 24-month survival on targeted therapy.
- **Intermediate risk (2-3)**: Moderately reduced survival; authors suggest these patients may benefit from clinical trial participation.
- **High risk (4)**: Poor prognosis with significantly reduced 24-month survival; clinical trial enrollment and goals of care discussions are strongly recommended.

## References
- Soumerai JD, et al. Prognostic risk score for patients with relapsed or refractory chronic lymphocytic leukemia treated with targeted therapies. *Blood Adv.* 2019;3(21):3220-3227.
- MDCalc: BALL Score for Relapsed/Refractory CLL. https://www.mdcalc.com/calc/10562/ball-score-relapsed-refractory-cll

## How to Run
To calculate the BALL Score for a specific patient, run the following command:

bash
python "BALL Score for Relapsed-Refractory CLL/scripts/main.py" --patient_id <PATIENT_ID>


Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000637_13b18b17). The script will:
1. Query the EHR database for beta-2 microglobulin, hemoglobin, LDH (with reference ranges), and gender
2. Calculate the BALL score based on the four criteria
3. Output the score, risk group, and estimated 24-month overall survival