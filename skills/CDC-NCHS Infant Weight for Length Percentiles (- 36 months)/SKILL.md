---
name: CDC/NCHS Infant Weight for Length Percentiles (< 36 months)
description: Calculates weight-for-length percentiles and z-scores for infants from birth to 36 months using the CDC 2000 growth charts and LMS method. Used to assess whether an infant's weight is appropriate for their recumbent length.
inputs:
  - name: sex
    type: string
    description: Sex of the infant (male/female)
  - name: recumbent_length_cm
    type: float
    description: Recumbent length in centimeters (45.0 to 103.5)
  - name: weight_kg
    type: float
    description: Weight in kilograms
outputs:
  - name: z_score
    type: float
    description: Weight-for-length z-score (standard deviation from median)
  - name: percentile
    type: float
    description: Weight-for-length percentile (0-100)
  - name: interpretation
    type: string
    description: Clinical interpretation of the weight-for-length percentile
---

# CDC/NCHS Infant Weight for Length Percentiles (< 36 months)

## Description
This calculator determines the weight-for-length percentile and z-score for infants from birth to 36 months of age using the CDC 2000 growth charts. It uses the LMS (Lambda-Mu-Sigma) method to calculate exact z-scores and percentiles, which is the standard method recommended by the CDC for growth chart calculations.

The LMS method summarizes the growth reference data using three curves:
- **L** (Lambda): Box-Cox transformation for normality
- **M** (Mu): Median
- **S** (Sigma): Coefficient of variation

## Clinical Use Case
Weight-for-length percentiles are used to assess whether an infant's weight is proportionate to their length, independent of age. This is particularly useful for:
- Identifying acute undernutrition (wasting) - weight low for length
- Identifying overnutrition - weight high for length
- Evaluating preterm infants where age-based metrics may be misleading
- Assessing nutritional rehabilitation progress

A weight-for-length below the 3rd percentile suggests acute undernutrition/wasting, while above the 97th percentile suggests overnutrition/risk of obesity.

## Calculation Steps

1. **Determine the appropriate LMS parameters**: Look up the L, M, and S values for the infant's sex and recumbent length from the CDC wtleninf data table. Interpolate between adjacent length values if needed.

2. **Calculate the z-score** using the LMS formula:
   - If L ≠ 0: `Z = ((Weight / M)^L - 1) / (L × S)`
   - If L = 0: `Z = ln(Weight / M) / S`

3. **Convert z-score to percentile**: Use the standard normal cumulative distribution function (CDF) to convert the z-score to a percentile.

4. **Interpret the result**:
   - < 3rd percentile (Z < -1.88): Low weight-for-length (wasting/acute malnutrition)
   - 3rd to 97th percentile: Normal weight-for-length
   - > 97th percentile (Z > 1.88): High weight-for-length (overnutrition)

## Interpretation
- **Below 3rd percentile**: Indicates acute undernutrition (wasting). Clinical evaluation needed for underlying causes.
- **3rd to 5th percentile**: Borderline low; close monitoring recommended.
- **5th to 85th percentile**: Within normal range.
- **85th to 95th percentile**: Above average; monitor for trend.
- **Above 95th percentile**: Elevated weight-for-length; consider overnutrition risk.
- **Above 97th percentile**: High weight-for-length; clinical assessment recommended.

## References
- CDC Growth Charts: Percentile Data Files with LMS Values. https://www.cdc.gov/growthcharts/cdc-data-files.htm
- Kuczmarski RJ, et al. 2000 CDC Growth Charts for the United States: methods and development. Vital Health Stat 11. 2002;(246):1-190.
- Cole TJ, Green PJ. Smoothing reference centile curves: the LMS method and penalized likelihood. Stat Med. 1992;11(10):1305-1319.

## How to Run

python CDC-NCHS Infant Weight for Length Percentiles (- 36 months)/scripts/main.py --patient_id <PATIENT_ID>
