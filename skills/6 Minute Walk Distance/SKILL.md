---
name: 6 Minute Walk Distance
description: Calculates predicted 6-minute walk distance (6MWD) for healthy adults using validated reference equations, compares achieved distance to predicted values, and interprets functional limitation severity in the context of COPD.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve demographics (age, sex, height, weight) from the EHR
  - name: achieved_6mwd
    type: float
    description: The distance walked (in meters) during the standardized 6-minute walk test
outputs:
  - name: predicted_6mwd_enright_1998
    type: float
    description: Predicted 6MWD using Enright & Sherrill (1998) equation for healthy adults
  - name: predicted_6mwd_enright_2003
    type: float
    description: Predicted 6MWD using Enright et al. (2003) equation for older adults
  - name: percent_predicted
    type: float
    description: Achieved 6MWD as a percentage of the average predicted value
  - name: severity_category
    type: string
    description: Functional limitation severity category (Severe <350m, Moderate 350-399m, Mild ≥400m)
  - name: bode_6mwd_score
    type: integer
    description: BODE Index contribution from 6MWD (0: ≥350m, 1: 250-349m, 2: 150-249m, 3: <150m)
---

# 6 Minute Walk Distance

## Description
The 6-Minute Walk Test (6MWT) is a submaximal exercise test used to assess aerobic capacity and functional exercise capacity. The patient walks as far as possible in 6 minutes along a flat, straight corridor. This calculator estimates the predicted 6MWD based on patient demographics using validated reference equations, compares the achieved distance against predicted norms, and interprets the result in the context of COPD severity.

## Clinical Use Case
- Assessing functional exercise capacity in COPD patients
- Quantifying the degree of functional limitation
- Guiding pulmonary rehabilitation eligibility decisions
- Contributing to BODE Index calculation for COPD prognosis
- Monitoring disease progression or response to interventions over time

## Calculation Steps

### Reference Equations

1. **Enright & Sherrill (1998)** — Healthy adults aged 40–80:
   - Men: 6MWD = (7.57 × height_cm) − (5.02 × age) − (1.76 × weight_kg) − 309
   - Women: 6MWD = (2.11 × height_cm) − (5.78 × age) − (2.29 × weight_kg) + 667

2. **Enright et al. (2003)** — Older adults (Cardiovascular Health Study, age ≥65):
   - Men: 6MWD = (3.45 × height_cm) − (4.65 × age) − (0.89 × weight_kg) + 324.5
   - Women: 6MWD = (2.38 × height_cm) − (3.76 × age) − (1.49 × weight_kg) + 399.2

### Interpretation

- **Percent of Predicted**: <60% indicates significant functional impairment
- **COPD Severity Thresholds**:
  - <350 m: Severe functional limitation (increased mortality risk, strong PR indication)
  - 350–399 m: Moderate functional limitation
  - ≥400 m: Mild functional limitation

- **BODE Index Contribution**:
  - 0 points: ≥350 m
  - 1 point: 250–349 m
  - 2 points: 150–249 m
  - 3 points: <150 m

- **Minimal Clinically Important Difference (MCID)**: 25–35 meters in COPD

## How to Run

bash
python "6 Minute Walk Distance/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for patient demographics (age, gender, height, weight)
2. Calculate predicted 6MWD using Enright (1998) and Enright (2003) equations
3. Compute percent of predicted and classify severity
4. Assign BODE Index 6MWD component score
5. Output a structured JSON result

## References
- Enright PL, Sherrill DL. Reference equations for the six-minute walk in healthy adults. Am J Respir Crit Care Med. 1998;158(5):1384-1387.
- Enright PL, McBurnie MA, Bittner V, et al. The 6-min walk test: a quick measure of functional status in elderly adults. Chest. 2003;123(2):387-398.
- Celli BR, Cote CG, Marin JM, et al. The body-mass index, airflow obstruction, dyspnea, and exercise capacity index in chronic obstructive pulmonary disease. N Engl J Med. 2004;350(10):1005-1012.
- Holland AE, Spruit MA, Troosters T, et al. An official European Respiratory Society/American Thoracic Society technical standard: field walking tests in chronic respiratory disease. Eur Respir J. 2014;44(6):1428-1446.