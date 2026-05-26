---
name: ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC
description: Determines 10-year risk of hard ASCVD (myocardial infarction, stroke, or death due to coronary heart disease or stroke) and provides statin recommendations based on AHA/ACC 2018 guidelines.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: ascvd_risk_10yr
    type: float
    description: Estimated 10-year ASCVD risk as a percentage
  - name: risk_category
    type: string
    description: Risk category (Low <5%, Borderline 5-7.5%, Intermediate 7.5-20%, High >=20%)
  - name: statin_recommendation
    type: string
    description: Guideline-based statin therapy recommendation
  - name: known_ascvd
    type: boolean
    description: Whether patient has known ASCVD history
---

# ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC

## Description
This calculator implements the 2013 ACC/AHA Pooled Cohort Equations (PCE) to estimate 10-year risk of a first hard ASCVD event (nonfatal myocardial infarction, coronary heart disease death, or nonfatal or fatal stroke) in adults aged 40-79 years. It also integrates the 2018 AHA/ACC Cholesterol Clinical Practice Guidelines algorithm for statin therapy recommendations, including assessment of known ASCVD as a high-risk criterion.

## Clinical Use Case
- Primary prevention risk assessment in adults aged 40-79 without known ASCVD
- Statin therapy decision-making based on risk category and LDL-C levels
- Patients with diabetes aged 40-75 are automatically considered for moderate-intensity statin
- Risk enhancers may upgrade statin intensity recommendation

## Calculation Steps

### Step 1: Check for Known ASCVD
- If patient has history of ACS, MI, stable angina, coronary/other arterial revascularization, stroke, TIA, or PAD from atherosclerosis → HIGH RISK → High-intensity statin recommended

### Step 2: Pooled Cohort Equations (for those without known ASCVD)
Inputs required:
- Age (40-79 years)
- Sex (male/female)
- Race (Black/non-Black)
- Total cholesterol (mg/dL)
- HDL cholesterol (mg/dL)
- Systolic blood pressure (mmHg)
- Hypertension treatment status (yes/no)
- Diabetes status (yes/no)
- Smoking status (yes/no)

The PCE uses sex- and race-specific regression coefficients to compute a linear predictor, then transforms it using the baseline survival function to obtain 10-year risk.

### Step 3: Risk Stratification
- Low risk: <5%
- Borderline risk: 5% to <7.5%
- Intermediate risk: 7.5% to <20%
- High risk: ≥20%

### Step 4: Statin Recommendation per 2018 AHA/ACC Guidelines
- Known ASCVD → High-intensity statin
- LDL-C ≥190 mg/dL → High-intensity statin
- Diabetes age 40-75 → Moderate-intensity statin (consider high-intensity if risk enhancers present or 10-year risk ≥7.5%)
- 10-year risk ≥20% → High-intensity statin
- 10-year risk 7.5-20% → Moderate-to-high intensity statin
- 10-year risk 5-7.5% with risk enhancers → Consider moderate-intensity statin
- 10-year risk <5% → Statin generally not recommended for primary prevention

### Risk Enhancers to Consider
- Family history of premature ASCVD
- Persistently elevated LDL-C ≥160 mg/dL
- Chronic kidney disease
- Metabolic syndrome
- Conditions specific to women (preeclampsia, premature menopause)
- Inflammatory diseases (RA, psoriasis, HIV)
- South Asian ethnicity
- Persistently elevated triglycerides ≥175 mg/dL
- hsCRP ≥2.0 mg/L
- Lp(a) >50 mg/dL
- ApoB ≥130 mg/dL
- Ankle-brachial index <0.9

## Interpretation
- 10-year ASCVD risk ≥7.5% generally warrants statin therapy discussion
- Diabetes patients aged 40-75 warrant at least moderate-intensity statin regardless of risk score
- Risk enhancers support statin initiation in borderline-risk patients
- Coronary artery calcium scoring may help with decision-making in intermediate-risk patients

## References
1. Goff DC Jr, et al. 2013 ACC/AHA Guideline on the Assessment of Cardiovascular Risk. Circulation. 2014;129(25 Suppl 2):S49-S73.
2. Grundy SM, et al. 2018 AHA/ACC/AACVPR/AAPA/ABC/ACPM/ADA/AGS/APhA/ASPC/NLA/PCNA Guideline on the Management of Blood Cholesterol. Circulation. 2019;139(25):e1082-e1143.
3. Arnett DK, et al. 2019 ACC/AHA Guideline on the Primary Prevention of Cardiovascular Disease. Circulation. 2019;140(11):e596-e646.

## How to Run
bash
python "ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC/scripts/main.py" --patient_id <PATIENT_ID>
