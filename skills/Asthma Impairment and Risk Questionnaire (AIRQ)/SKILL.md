---
name: Asthma Impairment and Risk Questionnaire (AIRQ)
description: >
  A 10-item, equally weighted, yes/no composite asthma control questionnaire
  that includes 7 impairment items (past 2 weeks) and 3 risk items (past 12 months).
  Total score 0–10; impairment subscore 0–7; risk subscore 0–3.
  Categories: Well-controlled (0–1), Not well-controlled (2–4), Very poorly controlled (5–10).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: airq_score
    type: integer
    description: Total AIRQ score (0–10)
  - name: control_category
    type: string
    description: >
      Well-controlled (0–1), Not well-controlled (2–4),
      Very poorly controlled (5–10)
  - name: impairment_score
    type: integer
    description: Score from the 7 impairment items (0–7)
  - name: risk_score
    type: integer
    description: Score from the 3 risk items (0–3)
---

# Asthma Impairment and Risk Questionnaire (AIRQ)

## Description
The AIRQ® is a 10-item, equally weighted, yes/no composite asthma control questionnaire
that includes 7 impairment items (assessing symptoms over the past 2 weeks) and 3 risk
items (assessing exacerbation history over the past 12 months). It is validated for
patients aged ≥12 years with a diagnosis of asthma.

## Clinical Use Case
Used to assess baseline asthma control and guide step-up/step-down decisions in
maintenance therapy. Complements acute severity scores (PRAM, PAS) by evaluating
chronic impairment and exacerbation risk.

## Calculation Steps

### Impairment Items (Past 2 Weeks) – each scored 0 (No) or 1 (Yes):

1. **Daytime symptoms >4 days**: Has coughing, wheezing, shortness of breath, or chest
   tightness bothered you during the day on more than 4 days?
2. **Nighttime awakening >1 time**: Has coughing, wheezing, shortness of breath, or chest
   tightness woken you up from sleep more than 1 time?
3. **Activity limitation daily**: Has coughing, wheezing, shortness of breath, or chest
   tightness limited the activities you want to do every day?
4. **Rescue inhaler use daily**: Has coughing, wheezing, shortness of breath, or chest
   tightness caused you to use your rescue inhaler or nebulizer every day?
5. **Social activity limitation**: Did you have to limit your social activities because of
   your asthma?
6. **Exercise limitation**: Did coughing, wheezing, shortness of breath, or chest tightness
   limit your ability to exercise?
7. **Perceived difficulty controlling asthma**: Did you feel that it was difficult to
   control your asthma?

### Risk Items (Past 12 Months) – each scored 0 (No) or 1 (Yes):

8. **Systemic steroid use**: Has coughing, wheezing, shortness of breath, or chest
   tightness caused you to take steroid pills or shots (e.g., prednisone)?
9. **ER or unplanned visit**: Has coughing, wheezing, shortness of breath, or chest
   tightness caused you to go to the emergency room or have unplanned visits to a
   health care provider?
10. **Hospitalization overnight**: Has coughing, wheezing, shortness of breath, or chest
    tightness caused you to stay in the hospital overnight?

### Total Score and Interpretation
- Sum all 10 item scores (0–10 range)
- **0–1**: Well-controlled asthma
- **2–4**: Not well-controlled asthma
- **5–10**: Very poorly controlled asthma

## Data Sources in EHR
The AIRQ is primarily a patient-reported instrument. EHR data can support scoring by:
- `diagnostic_record`: Identifying asthma diagnoses, exacerbation codes
- `examination_report`: Clinical notes documenting symptom frequency, activity limits
- `laboratory_result`: FEV1% predicted, eosinophil counts
- `visit_inpatient`: Emergency visits, hospitalizations, admission/discharge times
- `order_inpatient`: Medication orders including systemic corticosteroids, SABAs

Clinical context provided by the treating physician (symptom frequency, rescue use,
night waking, etc.) should be used to answer items not directly captured in structured
EHR fields.

## How to Run
bash
python "Asthma Impairment and Risk Questionnaire (AIRQ)/scripts/main.py" --patient_id <PATIENT_ID>



## References
- Murphy KR, et al. Development of the Asthma Impairment and Risk Questionnaire (AIRQ).
  J Allergy Clin Immunol Pract. 2020;8(7):2263-2274.
- Murphy KR, et al. Asthma Impairment and Risk Questionnaire (AIRQ) validation.
  Ann Allergy Asthma Immunol. 2021;127(5):573-580.
- MDCalc: https://www.mdcalc.com/calc/10495/asthma-impairment-risk-questionnaire-airq
- AIRQ official site: https://www.airqscore.com/