---
name: Body Roundness Index (BRI)
description: Calculates BRI from height and waist circumference to quantify visceral adiposity and body roundness, providing a more nuanced cardiometabolic risk assessment than BMI alone.
inputs:
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: waist_circumference_cm
    type: float
    description: Waist circumference in centimeters
outputs:
  - name: bri
    type: float
    description: Body Roundness Index value (typically ranges from ~1 to ~16)
  - name: risk_category
    type: string
    description: Cardiometabolic risk category based on BRI value
---

# Body Roundness Index (BRI)

## Description
The Body Roundness Index (BRI) is an anthropometric measure developed by Thomas et al. (2013) that combines height and waist circumference to estimate body shape and visceral adiposity. Unlike BMI, which only considers height and weight, BRI captures the distribution of body fat—specifically central/visceral adiposity—which is a stronger predictor of cardiometabolic risk.

## Clinical Use Case
BRI is used when assessing patients for:
- Visceral adiposity and central obesity
- Cardiometabolic risk beyond what BMI alone can indicate
- Body morphology classification in obesity workups
- Risk stratification for metabolic syndrome, cardiovascular disease, and type 2 diabetes

Particularly useful for patients where waist circumference suggests disproportionate visceral fat deposition relative to BMI.

## Data Sources
- **Height & Weight**: Retrieved from `vital_signs` table
- **Waist Circumference**: Retrieved first from `examination_report`, then from `admission_record.physical_examination` as fallback. Supports both cm and inch units (inches auto-converted to cm at 1 in = 2.54 cm).
- **Gender**: Retrieved from `patient_information` table

## Calculation Steps
1. Obtain patient height (H) in cm and waist circumference (WC) in cm (convert from inches if needed: 1 in = 2.54 cm)
2. Calculate the ratio: WC / (π × H)
3. Calculate eccentricity: e = √(1 - (WC / (π × H))²)
4. Calculate BRI: BRI = 364.2 - 365.5 × e

The formula derives from modeling the human body as an ellipse, where:
- Semi-major axis = H/2 (half of height)
- Semi-minor axis = WC/(2π) (waist radius)
- Eccentricity quantifies departure from circularity
- BRI transforms eccentricity into a more intuitive scale

## Interpretation
BRI values typically range from approximately 1 (very lean/linear body shape) to 16 (very round body shape):

| BRI Range | Risk Category | Interpretation |
|-----------|--------------|----------------|
| < 3.0     | Low          | Lean body habitus, low visceral adiposity |
| 3.0 - 5.0 | Moderate     | Average body roundness, moderate visceral adiposity |
| 5.0 - 7.0 | High         | Increased body roundness, high visceral adiposity |
| > 7.0     | Very High    | Marked central obesity, very high visceral adiposity |

Higher BRI values are associated with increased risk of:
- Metabolic syndrome
- Type 2 diabetes
- Cardiovascular disease
- All-cause mortality

## References
- Thomas DM, Bredlau C, Bosy-Westphal A, et al. Relationships between body roundness with body fat and visceral adipose tissue emerging from a new geometrical model. Obesity (Silver Spring). 2013;21(11):2264-2271.
- Chang Y, Guo X, Chen Y, et al. A body shape index and body roundness index: two new body indices to identify diabetes mellitus risk among hypertensive patients. Sci Rep. 2018;8(1):36.

## How to Run
bash
python Body\ Roundness\ Index\ \(BRI\)/scripts/main.py --patient_id <PATIENT_ID>

# If waist circumference is not in the EHR, provide it as a command-line argument:
python Body\ Roundness\ Index\ \(BRI\)/scripts/main.py --patient_id <PATIENT_ID> --waist_circumference 44 --waist_unit inches
python Body\ Roundness\ Index\ \(BRI\)/scripts/main.py --patient_id <PATIENT_ID> --waist_circumference 111.76 --waist_unit cm
