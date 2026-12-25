---
name: CDC/NCHS Infant Head Circumference for Age Percentiles (<36 months)
description: Calculates head circumference-for-age percentile for infants under 36 months using CDC/NCHS 2000 Growth Charts LMS method. Supports corrected age for premature infants.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query EHR data
outputs:
  - name: z_score
    type: float
    description: The Z-score for head circumference-for-age based on CDC/NCHS standards
  - name: percentile
    type: float
    description: The percentile rank for head circumference-for-age based on CDC/NCHS standards
---

# CDC/NCHS Infant Head Circumference for Age Percentiles (<36 months)

## Description
This calculator determines the head circumference-for-age percentile and Z-score for infants from birth to 36 months of age, using the CDC/NCHS 2000 Growth Charts. It uses the LMS (Lambda-Mu-Sigma) method to compute standardized scores. For premature infants, it applies corrected (gestation-adjusted) age to ensure appropriate comparison against reference populations.

## Clinical Use Case
- Assessing head growth in infants and toddlers (<36 months)
- Evaluating head circumference trajectories in premature infants using corrected age
- Identifying infants with microcephaly (e.g., <3rd percentile) or macrocephaly (e.g., >97th percentile)
- Screening for neurodevelopmental concerns related to abnormal head growth
- Tracking longitudinal head growth during well-child visits

## Calculation Steps
1. **Retrieve patient data**: Query EHR for sex, birth_date, and EDD (estimated due date) from patient_information and admission_record/examination_report tables.
2. **Calculate prematurity**: Determine weeks of prematurity as (EDD - DOB) / 7 days.
3. **Determine corrected age**: If premature (EDD > DOB), corrected age = chronological age - (weeks_premature / 4.345). Otherwise, corrected age = chronological age.
4. **Retrieve head circumference measurement**: Get head circumference from vital_signs or examination_report.
5. **Select LMS parameters**: Use CDC/NCHS 2000 LMS reference values for the appropriate sex and corrected age (in months). Interpolate between tabulated ages when necessary.
6. **Compute Z-score**: Using the LMS formula:
   - If L ≠ 0: Z = [(X/M)^L - 1] / (L × S)
   - If L = 0: Z = ln(X/M) / S
   where X = measured head circumference, L = power (Box-Cox), M = median, S = coefficient of variation.
7. **Convert to percentile**: Percentile = Φ(Z) × 100, where Φ is the standard normal CDF.

## Interpretation
- **<3rd percentile**: May indicate microcephaly; warrants further evaluation for neurodevelopmental concerns
- **3rd-97th percentile**: Within normal range
- **>97th percentile**: May indicate macrocephaly; consider further assessment for hydrocephalus or other conditions
- For premature infants (<37 weeks GA), corrected age should be used for growth assessment during the first 2-3 years of life
- AAP recommends correcting for prematurity up to 24 months corrected age for head circumference assessment

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- CDC Growth Charts: United States, 2000. National Center for Health Statistics.
- Kuczmarski RJ, Ogden CL, Guo SS, et al. CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11. 2002;(246):1-190.
- CDC Percentile Data Files with LMS Values: https://www.cdc.gov/growthcharts/cdc-data-files.htm
- CDC LMS Z-score data file: https://www.cdc.gov/growthcharts/data/zscore/hcageinf.csv