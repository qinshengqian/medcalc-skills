---
name: CDC/NCHS Infant Weight for Length Percentiles (< 36 months)
description: Calculates weight-for-length Z-score and percentile for infants under 36 months using CDC/NCHS 2000 growth chart LMS parameters.
inputs:
  - name: sex
    type: string
    description: Sex of the infant (Male or Female)
  - name: length_cm
    type: float
    description: Recumbent length in centimeters (45.0 to 103.0)
  - name: weight_kg
    type: float
    description: Weight in kilograms (unclothed or dry diaper)
outputs:
  - name: z_score
    type: float
    description: Weight-for-length Z-score indicating standard deviations from the median
  - name: percentile
    type: float
    description: Weight-for-length percentile based on CDC 2000 growth charts
---

# CDC/NCHS Infant Weight for Length Percentiles (< 36 months)

## Description
This calculator computes the weight-for-length Z-score and percentile for infants from birth to 36 months of age, using the CDC/NCHS 2000 growth chart LMS (Lambda-Mu-Sigma) parameters. The weight-for-length index is particularly useful for assessing nutritional status independent of age, making it ideal for evaluating infants who were born prematurely and whose chronological age may not reflect their developmental stage.

## Clinical Use Case
- Assessing whether an infant's weight is proportionate to their length
- Distinguishing between acute malnutrition (wasting, where weight drops relative to length) and chronic growth concerns
- Evaluating nutritional status in premature infants using corrected age considerations
- Monitoring catch-up growth in formerly preterm infants
- Identifying infants who may need nutritional intervention or closer monitoring

## Calculation Steps
1. **Retrieve patient data**: Sex, recumbent length (cm), and weight (kg) from vital_signs and patient_information tables
2. **Look up LMS parameters**: Use CDC 2000 growth chart LMS parameters for weight-for-length, specific to the infant's sex
3. **Interpolate**: If the measured length falls between tabulated values, perform linear interpolation to obtain L, M, and S values
4. **Calculate Z-score**: Using the LMS method:
   - If L ≠ 0: Z = [(Weight / M)^L - 1] / (L × S)
   - If L = 0: Z = ln(Weight / M) / S
5. **Convert to percentile**: Convert the Z-score to a percentile using the standard normal cumulative distribution function
6. **Clamp extremes**: Z-scores below -3.09 return 0.1st percentile; Z-scores above 3.09 return 99.9th percentile

## Interpretation
- **< 3rd percentile**: Possible underweight/wasting; may indicate acute malnutrition requiring nutritional intervention
- **3rd - 5th percentile**: Borderline low; close monitoring recommended
- **5th - 85th percentile**: Normal weight-for-length range
- **85th - 95th percentile**: Above average; monitor for potential overnutrition
- **> 95th percentile**: Possible overweight; may require dietary assessment

For preterm infants, this weight-for-length assessment is especially valuable as it evaluates nutritional status independent of age, complementing age-based growth assessments that use corrected age.

## How to Run
Execute the script with the patient_id argument:
bash
python CDC-NCHS Infant Weight for Length Percentiles lt 36 months/scripts/main.py --patient_id <PATIENT_ID>


Example:
bash
python CDC-NCHS Infant Weight for Length Percentiles lt 36 months/scripts/main.py --patient_id P000855_4d5102d5


## References
- CDC Growth Charts: United States, 2000. National Center for Health Statistics.
- LMS Parameters for Boys/Girls: Infant Weight for Length. NHANES, CDC/National Center for Health Statistics.
- Kuczmarski RJ, Ogden CL, Guo SS, et al. CDC Growth Charts for the United States: Methods and Development. Vital and Health Statistics Series 11, No. 246. 2002.