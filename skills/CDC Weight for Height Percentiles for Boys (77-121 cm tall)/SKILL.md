---
name: CDC Weight for Height Percentiles for Boys (77-121 cm tall)
description: Calculates weight-for-height z-scores and percentiles for boys 77-121 cm tall using CDC 2000 Growth Chart LMS parameters. Used for children >= 24 months where standing height is used for the 2-20 year growth framework.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: z_score
    type: float
    description: The z-score indicating standard deviations from the median weight for height
  - name: percentile
    type: float
    description: The percentile ranking of the patient's weight relative to height-matched male peers
---

# CDC Weight for Height Percentiles for Boys (77-121 cm tall)

## Description
This calculator computes weight-for-height (also called weight-for-stature) z-scores and percentiles for boys with standing heights between 77 and 121 cm using the LMS (Lambda-Mu-Sigma) method based on the CDC 2000 Growth Charts (NHANES data). This chart is used for children aged 2-5 years who are measured standing, and is part of the transition from infant recumbent measurements to the older-child growth framework.

## Clinical Use Case
- Assess weight proportionality relative to height in boys aged 2-5 years
- Identify wasting (low weight-for-height) or overweight (high weight-for-height)
- Evaluate children born preterm who have transitioned to standing height measurements
- Complement the BMI-for-age assessment for early childhood nutrition monitoring
- Used alongside the 2-20 year growth charts for comprehensive growth assessment

## Calculation Steps
1. Retrieve patient sex, standing height, and weight measurements from EHR
2. Validate that the patient is male and height falls within 77-121 cm range
3. Download CDC weight-for-stature LMS reference data (wtstat.csv)
4. Filter for boys (Sex=1) and interpolate L, M, S parameters at the patient's exact height
5. Calculate z-score using LMS formula:
   - If L ≠ 0: z = ((weight/M)^L - 1) / (L × S)
   - If L = 0: z = ln(weight/M) / S
6. Convert z-score to percentile using the standard normal cumulative distribution function

## Interpretation
- Percentile 5th-95th: Normal weight-for-height range
- Percentile <3rd: Possible wasting/underweight; further evaluation recommended
- Percentile 3rd-5th: Borderline low; close monitoring recommended
- Percentile 95th-97th: Borderline overweight
- Percentile >97th: Possible overweight; further evaluation recommended
- Z-scores provide more precision at extremes than percentiles
- Crossing 2 major percentile lines may indicate a nutritional concern

## How to Run
bash
python "CDC Weight for Height Percentiles for Boys (77-121 cm tall)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- CDC Growth Charts: United States, 2000. National Center for Health Statistics.
- Kuczmarski RJ, Ogden CL, Guo SS, et al. CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11. 2002;(246):1-190.
- LMS Parameters for Boys: Weight for Stature, NHANES, CDC/National Center for Health Statistics.
- CDCref_d.csv reference data file from CDC SAS program for growth charts.
