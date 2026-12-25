---
name: Fat Free Mass (FFM)
description: Estimates fat free mass (lean body mass) using the Janmahasatian formula based on sex, weight, and BMI. Also computes body fat mass and body fat percentage.
inputs:
  - name: sex
    type: string
    description: Biological sex of the patient (Male or Female)
  - name: weight_kg
    type: float
    description: Body weight in kilograms
  - name: height_cm
    type: float
    description: Height in centimeters
outputs:
  - name: bmi
    type: float
    description: Body Mass Index (kg/m²)
  - name: ffm_kg
    type: float
    description: Fat Free Mass in kilograms
  - name: body_fat_mass_kg
    type: float
    description: Body Fat Mass in kilograms
  - name: body_fat_percentage
    type: float
    description: Body Fat Percentage (%)
---

# Fat Free Mass (FFM)

## Description
Calculates Fat Free Mass (FFM), also known as Lean Body Mass, using the Janmahasatian et al. (2005) formula. This method estimates FFM from sex, weight, and BMI, providing a simple yet validated approach to body composition assessment without requiring specialized equipment.

## Clinical Use Case
- Estimating lean tissue vs fat mass in patients undergoing weight management
- Setting appropriate protein targets to protect muscle mass during weight loss
- Assessing metabolic needs and caloric requirements more accurately than weight alone
- Evaluating cardiometabolic risk associated with excess fat mass
- Guiding pharmacokinetic dosing for lipophilic medications

## Calculation Steps
1. Calculate BMI = weight (kg) / [height (m)]²
2. Apply the Janmahasatian formula:
   - **Males**: FFM = (9270 × weight) / (6680 + 216 × BMI)
   - **Females**: FFM = (9270 × weight) / (8780 + 244 × BMI)
3. Calculate Body Fat Mass = weight − FFM
4. Calculate Body Fat Percentage = (Body Fat Mass / weight) × 100

## Interpretation
- Normal body fat percentage ranges: Males 10–25%, Females 18–30%
- FFM represents all non-fat tissue: muscle, bone, organs, water
- Lower FFM relative to total weight suggests higher cardiometabolic risk
- FFM is critical for drug dosing of water-soluble and lipophilic medications

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Janmahasatian S, Duffull SB, Ash S, Ward LC, Byrne NM, Green B. Quantification of lean bodyweight. Clin Pharmacokinet. 2005;44(10):1051-65.