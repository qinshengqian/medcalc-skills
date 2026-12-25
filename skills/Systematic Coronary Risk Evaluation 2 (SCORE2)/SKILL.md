---
name: Systematic Coronary Risk Evaluation 2 (SCORE2)
description: Predicts 10-year CVD risk in patients without prior CVD. For patients with type 2 diabetes, uses the SCORE2-Diabetes variant.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: score2_risk_percent
    type: float
    description: Predicted 10-year risk of fatal and non-fatal cardiovascular disease events (%)
  - name: risk_category
    type: string
    description: Risk stratification category (Low to moderate, High, or Very high)
  - name: calculator_used
    type: string
    description: Which variant was used (SCORE2 or SCORE2-Diabetes)
---

# Systematic Coronary Risk Evaluation 2 (SCORE2)

## Description
SCORE2 is the European Society of Cardiology's updated model for estimating 10-year risk of fatal and non-fatal cardiovascular disease (CVD) events in apparently healthy individuals aged 40-69 years without prior CVD. For patients with type 2 diabetes, the SCORE2-Diabetes variant is used instead, which incorporates diabetes-specific risk factors.

## Clinical Use Case
Use SCORE2 to guide primary prevention decisions in European patients aged 40-69 without established CVD. When the patient has type 2 diabetes, use SCORE2-Diabetes which accounts for diabetes duration, HbA1c, and eGFR. The risk estimate informs whether lipid-lowering therapy, blood pressure management, or other risk factor interventions should be initiated.

## Calculation Steps

### Step 1: Determine Appropriate Calculator Variant
- If the patient has type 2 diabetes (ICD-10 codes E11.x), use **SCORE2-Diabetes**
- If the patient does not have diabetes, use **SCORE2**

### Step 2: Extract Required Variables
**SCORE2 inputs:**
- Age (years)
- Sex (male/female)
- Smoking status (current smoker: yes/no)
- Systolic blood pressure (mmHg)
- Total cholesterol (mg/dL)
- HDL cholesterol (mg/dL)
- Risk region (Low/Moderate/High/Very high - based on country of residence)

**SCORE2-Diabetes additional inputs:**
- Diabetes duration (years)
- HbA1c (%)
- eGFR (mL/min/1.73 m²)
- Age at diabetes onset (years)

### Step 3: Calculate Non-HDL Cholesterol
Non-HDL = Total Cholesterol - HDL Cholesterol

### Step 4: Compute Linear Predictor
Using the appropriate Cox regression coefficients for age, sex, smoking, SBP, non-HDL, HDL, and diabetes-specific variables.

### Step 5: Apply Baseline Survival and Compute Risk
10-year risk = (1 - baseline_survival^exp(linear_predictor)) × 100%

### Step 6: Determine Risk Category
**For patients <50 years old:**
- Low to moderate risk: <2.5%
- High risk: 2.5% to <7.5%
- Very high risk: ≥7.5%

**For patients 50-69 years old:**
- Low to moderate risk: <5%
- High risk: 5% to <10%
- Very high risk: ≥10%

## Interpretation
- **Low to moderate risk:** Risk factor treatment plan generally not recommended
- **High risk:** Risk factor treatment plan should be considered (blood pressure and LDL-C control)
- **Very high risk:** Risk factor treatment plan should be recommended (blood pressure and LDL-C control, statin therapy)

## References
- SCORE2 working group. Eur Heart J. 2021;42(25):2439-2454.
- SCORE2-Diabetes working group. Eur Heart J. 2023;44(22):1979-1992.
- 2021 ESC Guidelines on cardiovascular disease prevention. Eur Heart J. 2021;42(34):3227-3337.

## How to Run
bash
python "Systematic Coronary Risk Evaluation 2 (SCORE2)/scripts/main.py" --patient_id <PATIENT_ID>
