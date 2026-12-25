---
name: CDC/NCHS Infant Weight for Age Percentiles (<36 months)
description: Calculates weight-for-age z-score and percentile for infants (both sexes) aged 0 to 36 months using CDC/NCHS Growth Charts LMS parameters, with support for corrected age in premature infants.
inputs:
  - name: patient_id
    type: string
    description: The patient ID used to look up birth date, gender, visit date, and weight from the EHR database.
outputs:
  - name: z_score
    type: float
    description: The weight-for-age z-score based on CDC/NCHS LMS parameters.
  - name: percentile
    type: float
    description: The weight-for-age percentile based on the CDC/NCHS Growth Charts for infants <36 months.
---

# CDC/NCHS Infant Weight for Age Percentiles (<36 months)

## Description
This calculator determines the weight-for-age percentile and z-score for infants aged 0 to 36 months (birth to 36 months) using the CDC/NCHS Growth Charts. It uses the LMS (Lambda-Mu-Sigma) method with weight-for-age LMS parameters published by the CDC. For premature infants (born before 37 weeks gestation), it applies corrected (adjusted) age rather than chronological age.

## Clinical Use Case
Used to assess body weight in infants aged 0-36 months relative to age-matched peers. For premature infants, corrected age should be used on infant growth charts to account for the expected growth that would have occurred in utero. Corrected age = chronological age - (number of weeks premature). This is particularly important during the first 2-3 years of life.

## Calculation Steps
1. **Retrieve patient data**: From the EHR database, obtain the patient's birth date, gender, visit date, and weight measurement. Also retrieve estimated due date (EDD) from obstetric records or admission records to determine degree of prematurity.
2. **Determine prematurity**: If EDD is available, calculate weeks premature = (EDD - birth_date) / 7. If weeks premature >= 2, the infant is considered premature and corrected age should be used.
3. **Calculate age in months**: 
   - Chronological age = (visit_date - birth_date) / 30.4375
   - Corrected age = chronological age - (weeks_premature / 4.345) if premature, otherwise same as chronological age
4. **Look up LMS parameters**: Interpolate the L, M, and S values from the CDC infant weight-for-age data table (wtageinf.csv) at the calculated (corrected) age.
5. **Compute z-score**: Using the LMS formula:
   - If |L| > 0.001: Z = [((weight/M)^L) - 1] / (L × S)
   - If |L| ≤ 0.001: Z = ln(weight/M) / S
6. **Compute percentile**: Convert the z-score to a percentile using the standard normal CDF.

## Interpretation
- **< 3rd percentile (z < -1.88)**: May indicate failure to thrive or underweight; warrants further evaluation.
- **3rd to 5th percentile (z -1.88 to -1.65)**: Borderline low; monitor closely.
- **5th to 85th percentile (z -1.65 to 1.04)**: Normal weight range.
- **85th to 95th percentile (z 1.04 to 1.65)**: Above average; nutritional counseling may be beneficial.
- **> 95th percentile (z > 1.65)**: High weight; further evaluation and intervention recommended.
- Z-scores beyond ±3 may indicate data errors or extreme growth patterns requiring clinical correlation.

## References
- CDC Growth Charts: Percentile Data Files with LMS Values. https://www.cdc.gov/growthcharts/cdc-data-files.htm
- Kuczmarski RJ, et al. 2000 CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11(246), 2002.
- Cole TJ, Green PJ. Smoothing reference centile curves: the LMS method and penalized likelihood. Stat Med. 1992;11(10):1305-1319.

## How to Run
bash
python "CDC_NCHS Infant Weight for Age Percentiles (less than 36 months)/scripts/main.py" --patient_id <PATIENT_ID>