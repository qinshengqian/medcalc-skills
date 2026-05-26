---
name: Basal Energy Expenditure
description: Calculates Basal Energy Expenditure (BEE) using the Harris-Benedict equation, with support for adjusted body weight in obese patients.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: bee_kcal_day
    type: float
    description: Basal Energy Expenditure in kcal/day
  - name: weight_used
    type: float
    description: The weight (kg) used in the BEE calculation (actual, ideal, or adjusted)
  - name: weight_type
    type: string
    description: Type of weight used (Actual, Ideal, or Adjusted)
---

# Basal Energy Expenditure (Harris-Benedict Equation)

## Description
Calculates Basal Energy Expenditure (BEE) using the classic Harris-Benedict equation. For obese patients (BMI ≥ 30 or actual weight ≥ 150% of IBW), the Adjusted Body Weight is used instead of actual weight to avoid overestimating energy needs.

## Clinical Use Case
Used to estimate basal metabolic rate in hospitalized and critically ill patients. In the ICU, BEE serves as the foundation for determining caloric targets, typically with stress/activity factors applied. For obese critically ill patients, using actual weight overestimates energy expenditure; adjusted body weight provides a more appropriate estimate.

## Calculation Steps

### Step 1: Determine Ideal Body Weight (IBW) using Devine Formula
- **Males:** IBW (kg) = 50 + 2.3 × (height in inches − 60)
- **Females:** IBW (kg) = 45.5 + 2.3 × (height in inches − 60)

### Step 2: Determine Weight to Use
- If actual weight < 130% of IBW → use Actual Weight
- If actual weight ≥ 130% of IBW → use Adjusted Body Weight
  - AdjBW = IBW + 0.4 × (Actual Weight − IBW)

### Step 3: Calculate BEE using Harris-Benedict Equation
- **Males:** BEE = 66.5 + (13.75 × weight_kg) + (5.003 × height_cm) − (6.775 × age_years)
- **Females:** BEE = 655.1 + (9.563 × weight_kg) + (1.850 × height_cm) − (4.676 × age_years)

Where weight_kg is the appropriate weight determined in Step 2.

## Interpretation
- BEE represents the energy expenditure at complete rest under thermoneutral conditions
- In critically ill patients, total energy expenditure typically ranges from 1.0–1.3 × BEE depending on illness severity
- For high NUTRIC score patients, early trophic feeding (≤80% of target) for the first 48–72 hours is recommended, with gradual advancement
- Permissive underfeeding (60–80% of caloric target) may be appropriate for obese ICU patients with significant metabolic derangements

## References
- Harris JA, Benedict FG. A Biometric Study of Human Basal Metabolism. PNAS 1918;4(12):370-373.
- Krenitsky J. Adjusted body weight, pro: evidence to support the use of adjusted body weight in calculating calorie requirements. Nutr Clin Pract. 2005;20(4):468-473.
- McClave SA et al. Guidelines for the Provision and Assessment of Nutrition Support Therapy in the Adult Critically Ill Patient: ASPEN/SCCM. JPEN 2016;40(2):159-211.

## How to Run
bash
python Basal Energy Expenditure/scripts/main.py --patient_id <PATIENT_ID>
