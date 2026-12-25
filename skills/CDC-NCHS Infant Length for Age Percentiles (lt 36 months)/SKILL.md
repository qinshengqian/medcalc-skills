---
name: CDC/NCHS Infant Length for Age Percentiles (<36 months)
description: Calculates length-for-age percentile and Z-score for infants under 36 months using CDC/NCHS 2000 Growth Charts LMS method. Supports corrected age for premature infants and serial measurement trajectory analysis.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query EHR data
outputs:
  - name: z_score
    type: float
    description: The Z-score for length-for-age based on CDC/NCHS standards
  - name: percentile
    type: float
    description: The percentile rank for length-for-age based on CDC/NCHS standards
---

# CDC/NCHS Infant Length for Age Percentiles (<36 months)

## Description
This calculator determines the length-for-age percentile and Z-score for infants from birth to 36 months of age, using the CDC/NCHS 2000 Growth Charts. It uses the LMS (Lambda-Mu-Sigma) method to compute standardized scores. For premature infants, it applies corrected (gestation-adjusted) age until 24 months chronological age, after which chronological age is used per standard clinical practice. It also provides serial measurement trajectory analysis.

## Clinical Use Case
- Assessing linear growth in infants and toddlers (<36 months)
- Evaluating growth trajectories in premature infants using corrected age
- Identifying infants with faltering growth (e.g., <3rd percentile) or excessive growth (e.g., >97th percentile)
- Tracking longitudinal growth during well-child visits
- Determining whether age correction for prematurity is still indicated

## Calculation Steps
1. **Retrieve patient data**: Query EHR for sex, birth_date from patient_information; EDD/GA from examination_report and admission_record; serial length measurements from vital_signs.
2. **Calculate prematurity**: Determine weeks of prematurity as (EDD - DOB) / 7 days, or (40 - GA weeks) if GA is available.
3. **Age correction decision**: If premature (weeks_premature > 0) AND chronological age < 24 months, use corrected age = chronological age - (weeks_premature / 4.345). If chronological age >= 24 months, use chronological age without correction.
4. **Process serial measurements**: For each vital_signs measurement, calculate chronological age, determine appropriate age for plotting (corrected or chronological), and compute Z-score and percentile.
5. **Select LMS parameters**: Use CDC/NCHS 2000 LMS reference values for the appropriate sex and age (in months) with linear interpolation between tabulated ages.
6. **Compute Z-score**: Using the LMS formula:
   - If L ≠ 0: Z = [(X/M)^L - 1] / (L × S)
   - If L = 0: Z = ln(X/M) / S
   where X = measured length, L = power, M = median, S = coefficient of variation.
7. **Convert to percentile**: Percentile = Φ(Z) × 100, where Φ is the standard normal CDF.

## Interpretation
- **<3rd percentile**: May indicate faltering growth; warrants further evaluation
- **3rd-5th percentile**: Borderline; monitor closely
- **5th-97th percentile**: Within normal range
- **>97th percentile**: May indicate excessive linear growth; consider further assessment
- For premature infants, corrected age should be used for growth assessment during the first 24 months of life; after 24 months chronological age, use uncorrected chronological age

## References
- CDC Growth Charts: United States, 2000. National Center for Health Statistics.
- Kuczmarski RJ, Ogden CL, Guo SS, et al. CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11. 2002;(246):1-190.
- CDC Percentile Data Files with LMS Values: https://www.cdc.gov/growthcharts/cdc-data-files.htm

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
