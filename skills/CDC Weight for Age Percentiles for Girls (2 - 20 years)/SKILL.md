---
name: CDC Weight for Age Percentiles for Girls (2 - 20 years)
description: Calculates weight-for-age z-scores and percentiles for girls aged 2-20 years using CDC 2000 Growth Chart LMS parameters. Used for children >= 24 months where chronological age (not corrected age) is applied.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: z_score
    type: float
    description: The z-score indicating standard deviations from the median weight for age
  - name: percentile
    type: float
    description: The percentile ranking of the patient's weight relative to age-matched female peers
---

# CDC Weight for Age Percentiles for Girls (2 - 20 years)

## Description
This calculator computes weight-for-age z-scores and percentiles for girls aged 2 to 20 years using the LMS (Lambda-Mu-Sigma) method based on the CDC 2000 Growth Charts (NHANES data). For children born prematurely, corrected age should be used until 24 months; after 24 months, chronological age is used without correction.

## Clinical Use Case
- Assess weight status in girls aged 2-20 years
- Track weight trajectory over time on standard growth curves
- Identify underweight (<3rd percentile) or overweight (>97th percentile)
- Monitor weight gain as children transition from infancy through adolescence
- Evaluate children born preterm who have transitioned from corrected to chronological age at 24 months

## Calculation Steps
1. Retrieve patient birth date, sex, and serial weight measurements with dates from EHR
2. For each measurement at age >= 24 months, calculate chronological age in months
3. Look up L, M, S parameters from CDC reference table for the patient's age (interpolate if needed)
4. Calculate z-score using LMS formula:
   - If L ≠ 0: z = ((weight/M)^L - 1) / (L × S)
   - If L = 0: z = ln(weight/M) / S
5. Convert z-score to percentile using the standard normal cumulative distribution function

## Interpretation
- Percentile 3rd-97th: Normal weight range
- Percentile <3rd: Possible underweight; consider further evaluation
- Percentile >97th: Possible overweight
- Crossing 2 major percentile lines (e.g., 75th to 25th) may indicate growth concern
- Z-scores provide more precision at extremes than percentiles

## How to Run
bash
python "CDC Weight for Age Percentiles for Girls (2 - 20 years)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- CDC Growth Charts: United States, 2000. National Center for Health Statistics.
- Kuczmarski RJ, Ogden CL, Guo SS, et al. CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11. 2002;(246):1-190.
- LMS Parameters for Girls: Weight for Age, NHANES, CDC/National Center for Health Statistics.