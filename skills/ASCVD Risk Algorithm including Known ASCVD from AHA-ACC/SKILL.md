---
name: ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC
description: Determines 10-year risk of hard ASCVD (myocardial infarction, stroke, or death due to coronary heart disease or stroke) using the Pooled Cohort Equations (2013) and provides statin therapy recommendations based on the 2018 AHA/ACC Cholesterol Guideline algorithm, including evaluation for patients with known ASCVD.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query the EHR database for demographics, lab results, vital signs, diagnoses, and medication data
outputs:
  - name: ten_year_ascvd_risk
    type: float
    description: Estimated 10-year risk of hard ASCVD as a percentage
  - name: risk_category
    type: string
    description: Risk stratification category (High Risk, Moderate Risk, Intermediate Risk, Borderline Risk, Low Risk)
  - name: statin_recommendation
    type: string
    description: Guideline-directed statin therapy recommendation including intensity
  - name: risk_enhancers
    type: string
    description: List of identified ASCVD risk enhancers per 2018 AHA/ACC guidelines
---

# ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC

## Description
This calculator implements the 2013 ACC/AHA Pooled Cohort Equations to estimate 10-year risk of hard ASCVD (myocardial infarction, stroke, or death due to coronary heart disease or stroke) and integrates the 2018 AHA/ACC Cholesterol Guideline treatment algorithm to provide statin therapy recommendations. It specifically accounts for patients with known ASCVD, diabetes, and other risk factors.

## Clinical Use Case
- Primary prevention risk assessment for adults aged 40-79 without known ASCVD
- Secondary prevention classification for patients with established ASCVD
- Guiding statin therapy decisions (intensity and indication)
- Identifying risk enhancers that may upgrade treatment recommendations

## Calculation Steps

### Step 1: High-Risk Criteria Check
Determine if the patient has known ASCVD (history of ACS, MI, stable angina, coronary/other arterial revascularization, stroke, TIA, or PAD from atherosclerosis). If yes, patient is automatically classified as High Risk and recommended for high-intensity statin.

### Step 2: LDL Threshold Check
If LDL-C ≥ 190 mg/dL, patient is automatically High Risk and recommended for high-intensity statin regardless of other factors.

### Step 3: Pooled Cohort Equations (10-Year Risk Calculation)
For White males, the 2013 PCE formula uses:
- **Mean Xβ**: 61.182
- **Baseline survival (S₁₀)**: 0.9144
- **Coefficients**:
  - Age (ln): 12.344
  - Total cholesterol (ln): 11.853
  - TC × Age (ln): -2.664
  - HDL (ln): -7.990
  - HDL × Age (ln): 1.769
  - SBP untreated (ln): 1.764
  - SBP treated (ln): 1.769
  - Diabetes: 0.757
  - Current smoker: 0.533

**Formula**: 10-year risk = 1 - S₁₀^(exp(Xβ_individual - Xβ_mean))

### Step 4: Risk Category Assignment (2018 AHA/ACC Cholesterol Guideline)
1. **High Risk**: Clinical ASCVD, LDL ≥ 190, or 10-year risk ≥ 20%
2. **Diabetes-specific**: Age 40-75 with diabetes
   - If 10-year risk ≥ 20%: High-intensity statin
   - If 10-year risk < 20%: Moderate-intensity statin
3. **Intermediate Risk**: 10-year risk 7.5-20%
4. **Borderline Risk**: 10-year risk 5-7.5%
5. **Low Risk**: 10-year risk < 5%

### Step 5: Risk Enhancer Identification
Per 2018 guidelines, risk enhancers include:
- Family history of premature ASCVD
- Persistently elevated LDL-C ≥ 160 mg/dL
- Chronic kidney disease
- Metabolic syndrome
- Conditions specific to women
- Inflammatory diseases
- Ethnicity (e.g., South Asian)
- Persistently elevated triglycerides ≥ 175 mg/dL
- hsCRP ≥ 2.0 mg/L
- Lp(a) > 50 mg/dL
- ApoB ≥ 130 mg/dL
- ABI < 0.9

## Interpretation
- **10-year risk ≥ 20%**: High risk; high-intensity statin recommended
- **10-year risk 7.5-20%**: Intermediate risk; moderate-to-high intensity statin after clinician-patient discussion
- **10-year risk 5-7.5%**: Borderline risk; consider statin if risk enhancers present
- **10-year risk < 5%**: Low risk; lifestyle therapy generally sufficient
- **Diabetes (age 40-75)**: Statin indicated regardless; intensity guided by 10-year risk

## References
1. Goff DC Jr, et al. 2013 ACC/AHA Guideline on the Assessment of Cardiovascular Risk. *Circulation*. 2014;129(25 Suppl 2):S49-S73.
2. Grundy SM, et al. 2018 AHA/ACC/AACVPR/AAPA/ABC/ACPM/ADA/AGS/APhA/ASPC/NLA/PCNA Guideline on the Management of Blood Cholesterol. *Circulation*. 2019;139(25):e1082-e1143.
3. Arnett DK, et al. 2019 ACC/AHA Guideline on the Primary Prevention of Cardiovascular Disease. *Circulation*. 2019;140(11):e596-e646.

## How to Run
bash
python ASCVD Risk Algorithm including Known ASCVD from AHA-ACC/scripts/main.py --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for patient demographics, lab results, vital signs, and diagnoses
2. Calculate the 10-year ASCVD risk using the Pooled Cohort Equations
3. Assign a risk category per the 2018 AHA/ACC Cholesterol Guideline
4. Generate statin therapy recommendations
5. Identify applicable risk enhancers