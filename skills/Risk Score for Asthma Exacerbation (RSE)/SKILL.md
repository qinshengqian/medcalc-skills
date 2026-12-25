---
name: Risk Score for Asthma Exacerbation (RSE)
description: Predicts likelihood of asthma exacerbation within 6 months using BMI, ACQ-5 score, post-bronchodilator FEV1, rescue inhaler usage, and GINA treatment step.
inputs:
  - name: bmi_ge_30
    type: boolean
    description: Whether the patient's BMI is >= 30 kg/m²
  - name: acq5_score
    type: float
    description: Asthma Control Questionnaire-5 score (categorized as <1.5, 1.5-2.5, >=2.5)
  - name: fev1_percent_predicted
    type: float
    description: Post-bronchodilator FEV1 as percentage of predicted normal value
  - name: rescue_inhaler_per_day
    type: float
    description: Number of rescue inhaler uses per day (categorized as <2, 2-4, >=4)
  - name: gina_step_4_or_higher
    type: boolean
    description: Whether the patient is on GINA treatment step 4 or higher (medium-high ICS/LABA)
outputs:
  - name: rse_score
    type: integer
    description: Total Risk Score for Asthma Exacerbation (range 0-100)
  - name: risk_category
    type: string
    description: Risk category (Low, Moderate, or High) for exacerbation within 6 months
---

# Risk Score for Asthma Exacerbation (RSE)

## Description
The Risk Score for Asthma Exacerbation (RSE) predicts the likelihood of an asthma exacerbation within 6 months. It was developed from a large cohort by Dr. Eric Bateman and uses five clinical variables to stratify patients into risk categories.

## Clinical Use Case
Used in outpatient or post-acute settings to assess a patient's near-term risk of asthma exacerbation, guiding decisions about follow-up timing, controller therapy step-up, and action plan reinforcement.

## Calculation Steps
The RSE assigns points from five variables:

1. **BMI ≥ 30 kg/m²**: No = 0, Yes = +14
2. **ACQ-5 Score**: <1.5 = 0, 1.5–2.5 = +7, ≥2.5 = +13
3. **Post-bronchodilator FEV1 (% predicted)**: ≥90% = 0, 80%–90% = +13, <80% = +20
4. **Rescue inhaler usage per day**: <2 = 0, 2–4 = +11, ≥4 = +26
5. **GINA treatment step 4 or higher** (medium-high ICS/LABA): No = 0, Yes = +27

Total score = sum of all component points.

## Interpretation
- **Score ≥ 40**: High risk of exacerbation within 6 months
- **Score 20–39**: Moderate risk of exacerbation within 6 months
- **Score < 20**: Low risk of exacerbation within 6 months

## How to Run
bash
python Risk\ Score\ for\ Asthma\ Exacerbation\ \(RSE\)/scripts/main.py --patient_id <PATIENT_ID>


## References
- Bateman ED, et al. Development and validation of a risk score for asthma exacerbations. MDCalc: https://www.mdcalc.com/calc/3386/risk-score-asthma-exacerbation-rse
- The RSE has been developed from a large cohort and requires testing through validation studies.