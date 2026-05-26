---
name: Relative Fat Mass (RFM)
description: Estimates body fat percentage using height and waist circumference, providing a more accurate assessment of adiposity than BMI alone.
inputs:
  - name: gender
    type: string
    description: Patient gender (Male/Female)
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: waist_cm
    type: float
    description: Patient waist circumference in centimeters
outputs:
  - name: rfm_percentage
    type: float
    description: Estimated body fat percentage
  - name: classification
    type: string
    description: Body fat classification based on gender-specific thresholds
---

# Relative Fat Mass (RFM)

## Description
The Relative Fat Mass (RFM) is a simple anthropometric formula that estimates body fat percentage using only height and waist circumference. Developed by Woolcott and Bergman (2018), RFM has been shown to be a more accurate estimator of whole-body fat percentage than BMI, particularly because it accounts for the distribution of fat (central adiposity) which BMI cannot distinguish.

## Clinical Use Case
RFM is used when clinicians need a more accurate assessment of a patient's true adiposity burden beyond what BMI provides. It is especially useful for:
- Patients with high BMI who may or may not have excess body fat (e.g., athletes)
- Patients with normal BMI but central obesity ("normal weight obesity")
- Guiding intensity of metabolic workup and weight management interventions
- Tracking changes in body fat over time

## Calculation Steps
1. Obtain the patient's gender (Male or Female)
2. Obtain the patient's height in centimeters
3. Obtain the patient's waist circumference in centimeters (measured at the level of the umbilicus)
4. Calculate the height-to-waist ratio: height / waist
5. Apply the gender-specific formula:
   - **Males**: RFM = 64 - (20 × height / waist)
   - **Females**: RFM = 76 - (20 × height / waist)
6. Round the result to one decimal place

## Interpretation
### Body Fat Classification for Males
| Classification | Body Fat % |
|---|---|
| Essential Fat | 2-5% |
| Athletes | 6-13% |
| Fitness | 14-17% |
| Average | 18-24% |
| Obese | ≥25% |

### Body Fat Classification for Females
| Classification | Body Fat % |
|---|---|
| Essential Fat | 10-13% |
| Athletes | 14-20% |
| Fitness | 21-24% |
| Average | 25-31% |
| Obese | ≥32% |

## References
- Woolcott OO, Bergman RN. Relative fat mass (RFM) as a new estimator of whole-body fat percentage ─ A cross-sectional study in American adult individuals. Scientific Reports. 2018;8:10980. doi:10.1038/s41598-018-29362-1

## How to Run
bash
python Relative\ Fat\ Mass\ \(RFM\)/scripts/main.py --patient_id <PATIENT_ID> [--waist_cm <WAIST_IN_CM>]

If waist circumference is not found in the EHR database, it can be provided via the `--waist_cm` argument as a fallback.
