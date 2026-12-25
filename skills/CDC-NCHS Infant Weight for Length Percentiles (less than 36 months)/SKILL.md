---
name: CDC/NCHS Infant Weight for Length Percentiles (< 36 months)
description: Calculates weight-for-length Z-score and percentile for infants from birth to 36 months using CDC/NCHS 2000 growth chart LMS parameters. Used to assess proportionality of weight relative to length, helping distinguish acute malnutrition (wasting) from chronic growth concerns.
inputs:
  - name: sex
    type: string
    description: Sex of the infant (Male or Female)
  - name: length_cm
    type: float
    description: Recumbent length in centimeters (valid range 45.0–103.0 cm)
  - name: weight_kg
    type: float
    description: Weight in kilograms (measured unclothed or in dry diaper)
outputs:
  - name: z_score
    type: float
    description: Weight-for-length Z-score indicating standard deviations from the median
  - name: percentile
    type: float
    description: Weight-for-length percentile (0.1–99.9) based on CDC 2000 growth charts
---

# CDC/NCHS Infant Weight for Length Percentiles (< 36 months)

## Description
This calculator determines the weight-for-length Z-score and percentile for infants from birth to 36 months of age, using the CDC/NCHS 2000 growth chart LMS (Lambda-Mu-Sigma) parameters. Weight-for-length is an indicator of proportionality that helps identify wasting (acute malnutrition, where weight is low relative to length) or overweight/obesity.

## Clinical Use Case
- Assess whether an infant's weight is proportionate to their length
- Identify acute malnutrition (wasting) vs. chronic growth failure (stunting)
- Monitor nutritional status in preterm infants using corrected age for length expectations
- Evaluate catch-up growth in formerly malnourished infants

## Calculation Steps
1. Retrieve patient sex, length (cm), and weight (kg) from EHR (vital_signs table)
2. Look up CDC LMS parameters for the appropriate sex at the given length
3. Interpolate L, M, S values if the length falls between tabulated values
4. Calculate Z-score using the formula: Z = [(Weight/M)^L - 1] / (L × S)  
   - If L = 0, use: Z = ln(Weight/M) / S
5. Convert Z-score to percentile using the standard normal cumulative distribution function
6. Clamp extreme Z-scores: values beyond ±3.09 return percentiles of 0.1 or 99.9

## Interpretation
- **< 3rd percentile (Z < -1.88)**: Possible wasting/acute malnutrition — warrants nutritional intervention
- **3rd–97th percentile (Z -1.88 to 1.88)**: Normal weight-for-length proportionality
- **> 97th percentile (Z > 1.88)**: Possible overweight — may need dietary counseling
- Weight-for-length is independent of age and thus useful for preterm infants where age-based percentiles may be misleading

## How to Run
bash
python "CDC-NCHS Infant Weight for Length Percentiles (less than 36 months)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- CDC Growth Charts: United States, 2000. National Center for Health Statistics.
- LMS Parameters for Boys/Girls: Infant Weight for Length. NHANES, CDC/National Center for Health Statistics.
- Kuczmarski RJ, Ogden CL, Guo SS, et al. 2000 CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11. 2002;246:1-190.