---
name: BODE Index for COPD Survival
description: Multidimensional index combining BMI, airflow obstruction (FEV1), dyspnea (mMRC), and exercise capacity (6MWD) to predict mortality risk in COPD patients.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: bode_score
    type: integer
    description: Total BODE index score (0-10)
  - name: bode_category
    type: string
    description: Mortality risk category based on total score
  - name: four_year_survival
    type: string
    description: Estimated 4-year survival probability
---

# BODE Index for COPD Survival

## Description
The BODE Index is a multidimensional grading system for COPD that combines four components: Body mass index (B), degree of airflow Obstruction measured by FEV1 (O), Dyspnea assessed by the Modified Medical Research Council (mMRC) scale (D), and Exercise capacity measured by the 6-minute walk distance (E). It provides a better prediction of mortality than FEV1 alone.

## Clinical Use Case
Used to assess prognosis and estimate mortality risk in patients with established COPD. Helps guide discussions about disease severity, prognosis, and the need for pulmonary rehabilitation referral.

## Calculation Steps

### Step 1: Obtain BMI
Calculate or retrieve BMI from height and weight measurements.

### Step 2: Obtain FEV1 % predicted
Retrieve the most recent spirometry result showing FEV1 as a percentage of predicted value.

### Step 3: Assess mMRC Dyspnea Scale
Determine the patient's baseline dyspnea level using the Modified Medical Research Council scale:
- Grade 0: Not troubled by breathlessness except on strenuous exercise
- Grade 1: Short of breath when hurrying on level ground or walking up a slight hill
- Grade 2: Walks slower than people of the same age on level ground because of breathlessness, or has to stop for breath when walking at own pace on level ground
- Grade 3: Stops for breath after walking about 100 yards or after a few minutes on level ground
- Grade 4: Too breathless to leave the house, or breathless when dressing or undressing

### Step 4: Obtain 6-Minute Walk Distance
Retrieve the distance walked (in meters) during a standardized 6-minute walk test.

### Step 5: Score each component

| Variable | 0 points | 1 point | 2 points | 3 points |
|----------|----------|---------|----------|----------|
| FEV1 (% pred) | ≥65 | 50–64 | 36–49 | ≤35 |
| 6MWD (m) | ≥350 | 250–349 | 150–249 | ≤149 |
| mMRC score | 0–1 | 2 | 3 | 4 |
| BMI (kg/m²) | >21 | ≤21 | — | — |

### Step 6: Sum the points
Total BODE score = BMI score + FEV1 score + mMRC score + 6MWD score

## Interpretation

| BODE Score | Quadrant | 4-Year Survival | Risk Category |
|------------|----------|-----------------|---------------|
| 0–2 | 1 | ~80% | Low risk |
| 3–4 | 2 | ~70% | Moderate risk |
| 5–6 | 3 | ~55% | High risk |
| 7–10 | 4 | ~18% | Very high risk |

## References
- Celli BR, Cote CG, Marin JM, et al. The body-mass index, airflow obstruction, dyspnea, and exercise capacity index in chronic obstructive pulmonary disease. N Engl J Med. 2004;350(10):1005-1012.

## How to Run

python BODE\ Index\ for\ COPD\ Survival/scripts/main.py --patient_id <PATIENT_ID>
