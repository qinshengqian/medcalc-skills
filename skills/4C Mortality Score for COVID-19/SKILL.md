---
name: 4C Mortality Score for COVID-19
description: Predicts in-hospital mortality in patients admitted with COVID-19 based on age, sex, comorbidities, respiratory rate, oxygen saturation, GCS, BUN, and CRP.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: sex
    type: string
    description: Sex at birth (Male/Female)
  - name: comorbidity_count
    type: integer
    description: Number of comorbidities (chronic cardiac disease, chronic respiratory disease excluding asthma, chronic renal disease with eGFR ≤30, mild to severe liver disease, dementia, chronic neurological conditions, connective tissue disease, diabetes mellitus, HIV/AIDS, malignancy)
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: spo2_on_room_air
    type: boolean
    description: Whether peripheral oxygen saturation on room air is ≥92% (True if ≥92%, False if <92% or on supplemental oxygen)
  - name: gcs
    type: integer
    description: Glasgow Coma Scale score
  - name: bun
    type: float
    description: Blood Urea Nitrogen in mg/dL
  - name: crp
    type: float
    description: C-reactive protein in mg/L
outputs:
  - name: score
    type: integer
    description: Total 4C Mortality Score (0-21)
  - name: mortality_risk
    type: string
    description: Estimated in-hospital mortality risk category and percentage
---

# 4C Mortality Score for COVID-19

## Description
The 4C Mortality Score is a validated risk stratification tool developed by the ISARIC 4C (Coronavirus Clinical Characterisation Consortium) to predict in-hospital mortality for patients admitted to hospital with COVID-19. It outperforms existing scores and can be used to directly inform clinical decision making.

## Clinical Use Case
This score should be used for:
- Patients admitted to hospital with confirmed COVID-19
- Risk stratification to determine appropriate level of care
- Guiding goals-of-care discussions with patients and families
- Resource allocation during surge situations

**Not intended for:** Outpatient triage or discharge decisions at initial presentation.

## Calculation Steps

| Variable | Criteria | Points |
|---|---|---|
| **Age** | <50 | 0 |
| | 50–59 | +2 |
| | 60–69 | +4 |
| | 70–79 | +6 |
| | ≥80 | +7 |
| **Sex at birth** | Female | 0 |
| | Male | +1 |
| **Number of comorbidities** | 0 | 0 |
| | 1 | +1 |
| | ≥2 | +2 |
| **Respiratory rate** | <20 breaths/min | 0 |
| | 20–29 breaths/min | +1 |
| | ≥30 breaths/min | +2 |
| **SpO2 on room air** | ≥92% | 0 |
| | <92% or on supplemental O2 | +2 |
| **Glasgow Coma Scale** | 15 | 0 |
| | <15 | +2 |
| **BUN** | <19.6 mg/dL | 0 |
| | 19.6–39.2 mg/dL | +1 |
| | >39.2 mg/dL | +3 |
| **C-reactive protein** | <50 mg/L | 0 |
| | 50–99 mg/L | +1 |
| | ≥100 mg/L | +2 |

**Comorbidities include:** Chronic cardiac disease, chronic respiratory disease (excluding asthma), chronic renal disease (eGFR ≤30), mild to severe liver disease, dementia, chronic neurological conditions, connective tissue disease, diabetes mellitus, HIV/AIDS, and malignancy.

## Interpretation

| Score Range | Risk Category | Approximate Mortality |
|---|---|---|
| 0–3 | Low | 1.2–4.5% |
| 4–5 | Intermediate | 6.7–10.0% |
| 6–8 | High | 14.9–31.4% |
| ≥9 | Very High | ≥41.3% |

- **Low risk** – May be suitable for outpatient management
- **Intermediate risk** – May be suitable for general inpatient treatment
- **High risk** – May require aggressive treatment and higher level of monitoring
- **Very High risk** – Urgent ICU-level care; goals-of-care discussion warranted

## How to Run
bash
python "4C Mortality Score for COVID-19/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Knight SR, Ho A, Pius R, et al. Risk stratification of patients admitted to hospital with covid-19 using the ISARIC WHO Clinical Characterisation Protocol: development and validation of the 4C Mortality Score. BMJ. 2020;370:m3339. doi:10.1136/bmj.m3339
- ISARIC 4C Consortium: https://isaric4c.net/risk/4c/
- MDCalc: https://www.mdcalc.com/calc/10338/4c-mortality-score-covid-19