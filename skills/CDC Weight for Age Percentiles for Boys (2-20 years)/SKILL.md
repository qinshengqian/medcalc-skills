---
name: CDC Weight for Age Percentiles for Boys (2-20 years)
description: Calculates weight-for-age z-score and percentile for boys aged 2 to 20 years using CDC 2000 Growth Charts LMS parameters.
inputs:
  - name: patient_id
    type: string
    description: The patient ID used to look up birth date, gender, visit date, and weight from the EHR database.
outputs:
  - name: z_score
    type: float
    description: The weight-for-age z-score based on CDC 2000 LMS parameters.
  - name: percentile
    type: float
    description: The weight-for-age percentile based on the CDC 2000 Growth Charts for boys 2-20 years.
---

# CDC Weight for Age Percentiles for Boys (2-20 years)

## Description
This calculator determines the weight-for-age percentile and z-score for boys aged 2 to 20 years (24 to 240 months) using the CDC 2000 Growth Charts. It uses the LMS (Lambda-Mu-Sigma) method with weight-for-age LMS parameters published by the CDC.

## Clinical Use Case
Used to assess body weight in boys aged 2-20 years relative to age-matched peers. This is particularly useful for identifying underweight or overweight status and tracking weight trajectory over time. For premature infants who have reached 2 years of age chronologically, this chart should be used with chronological age for the 2-20 year growth standard.

## Calculation Steps
1. **Retrieve patient data**: From the EHR database, obtain the patient's birth date, visit date, and weight measurement.
2. **Calculate age in months**: Compute chronological age as (visit_date - birth_date) / 30.4375. For preterm children on the 2-20 year chart, chronological age is typically used.
3. **Look up LMS parameters**: Interpolate the L, M, and S values from the CDC weight-for-age data table for boys at the calculated age.
4. **Compute z-score**: Using the LMS formula:
   - If |L| > 0.001: Z = [((weight/M)^L) - 1] / (L × S)
   - If |L| ≤ 0.001: Z = ln(weight/M) / S
5. **Compute percentile**: Convert the z-score to a percentile using the standard normal CDF.

## Interpretation
- **< 3rd percentile (z < -1.88)**: May indicate underweight or failure to thrive; warrants further evaluation.
- **3rd to 5th percentile (z -1.88 to -1.65)**: Borderline low; monitor closely.
- **5th to 85th percentile (z -1.65 to 1.04)**: Normal weight range.
- **85th to 95th percentile (z 1.04 to 1.65)**: Overweight; nutritional counseling may be beneficial.
- **> 95th percentile (z > 1.65)**: Obese range; further evaluation and intervention recommended.
- Z-scores beyond ±3 may indicate data errors or extreme growth patterns requiring clinical correlation.

## References
- CDC Growth Charts: Percentile Data Files with LMS Values. https://www.cdc.gov/growthcharts/cdc-data-files.htm
- Kuczmarski RJ, et al. 2000 CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11(246), 2002.
- Cole TJ, Green PJ. Smoothing reference centile curves: the LMS method and penalized likelihood. Stat Med. 1992;11(10):1305-1319.

## How to Run
bash
python "CDC Weight for Age Percentiles for Boys (2-20 years)/scripts/main.py" --patient_id <PATIENT_ID>