---
name: ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC
description: >
  Determines 10-year risk of hard ASCVD (myocardial infarction, stroke, or death due to
  coronary heart disease or stroke) using the Pooled Cohort Equations, and provides
  statin therapy recommendations based on 2018 AHA/ACC Guideline on the Management of
  Blood Cholesterol, incorporating known ASCVD status, diabetes, LDL levels, and risk
  enhancers.
inputs:
  - name: patient_id
    type: string
    description: Unique patient identifier in the EHR database
outputs:
  - name: ten_year_ascvd_risk
    type: float
    description: 10-year ASCVD risk percentage calculated via Pooled Cohort Equations
  - name: risk_category
    type: string
    description: >
      Risk category classification: High (≥20%), Intermediate (7.5-<20%),
      Borderline (5-<7.5%), or Low (<5%)
  - name: known_ascvd
    type: boolean
    description: Whether the patient has clinical ASCVD
  - name: statin_recommendation
    type: string
    description: >
      Statin therapy recommendation: High-intensity statin, Moderate-intensity statin,
      Consider statin, or Statin not indicated
  - name: risk_enhancers
    type: string
    description: List of identified ASCVD risk enhancers for this patient
---

# ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC

## Description
This calculator implements the 2013 ACC/AHA Pooled Cohort Equations to estimate 10-year
risk of a first hard ASCVD event (nonfatal myocardial infarction, coronary heart disease
death, or nonfatal or fatal stroke) and integrates the 2018 AHA/ACC Cholesterol Guideline
algorithm for statin therapy recommendations. It accounts for known ASCVD status as
a high-risk criterion that automatically qualifies patients for high-intensity statin therapy.

## Clinical Use Case
Use this calculator for primary prevention patients aged 40-79 years to:
- Quantify 10-year ASCVD risk
- Determine whether statin therapy is indicated
- Guide statin intensity selection
- Identify risk enhancers that may influence treatment decisions

This is particularly relevant for patients with:
- Type 2 diabetes mellitus (automatic consideration for statin)
- Elevated LDL cholesterol (70-189 mg/dL)
- Treated or untreated hypertension
- Multiple cardiovascular risk factors

## Calculation Steps

### Step 1: Determine Known ASCVD Status
Check for history of:
- Acute coronary syndrome (ACS)
- Myocardial infarction (MI)
- Stable or unstable angina
- Coronary or other arterial revascularization
- Stroke or transient ischemic attack (TIA)
- Peripheral arterial disease (PAD) from atherosclerosis

If ASCVD is present → High-intensity statin indicated (skip to treatment).

### Step 2: Check LDL-C Threshold
- If LDL-C ≥ 190 mg/dL → High-intensity statin indicated

### Step 3: Calculate 10-Year ASCVD Risk (Pooled Cohort Equations)
Using sex- and race-specific coefficients:

**Inputs:** Age, total cholesterol, HDL-C, systolic BP, antihypertensive treatment,
diabetes status, smoking status, race

**Formula:** Risk = 1 - S₀^(exp(X - M))

Where:
- X = individual sum of coefficients × ln(predictors) + interaction terms
- S₀ = baseline survival at 10 years
- M = mean of X in derivation cohort

### Step 4: Apply Risk Categories
- High risk: ≥20%
- Intermediate risk: 7.5% to <20%
- Borderline risk: 5% to <7.5%
- Low risk: <5%

### Step 5: Determine Statin Recommendation
1. Clinical ASCVD → High-intensity statin
2. LDL-C ≥ 190 mg/dL → High-intensity statin
3. Diabetes age 40-75 with LDL 70-189 mg/dL → Moderate-intensity statin
   (consider high-intensity if 10-year risk ≥7.5% or risk enhancers present)
4. No diabetes, 10-year risk ≥7.5%, LDL 70-189 mg/dL → Moderate-to-high intensity statin
5. No diabetes, 10-year risk 5-7.5% → Consider moderate-intensity statin
   if risk enhancers present
6. 10-year risk <5% → Statin generally not indicated

### Step 6: Identify Risk Enhancers
- Family history of premature ASCVD
- Persistently elevated LDL-C ≥160 mg/dL
- Chronic kidney disease (eGFR <60)
- Metabolic syndrome
- Chronic inflammatory conditions (RA, psoriasis, HIV)
- South Asian ancestry
- Persistently elevated triglycerides ≥175 mg/dL
- hsCRP ≥2.0 mg/L
- Lp(a) >50 mg/dL
- ABI <0.9

## Interpretation

| Risk Category | 10-Year Risk | Statin Recommendation |
|--------------|-------------|---------------------|
| High | ≥20% | High-intensity statin |
| Intermediate | 7.5-<20% | Moderate-to-high intensity statin |
| Borderline | 5-<7.5% | Consider statin if risk enhancers |
| Low | <5% | Statin generally not indicated |

**For patients with diabetes:**
- Diabetes alone (age 40-75, LDL 70-189) → At least moderate-intensity statin
- Diabetes + 10-year risk ≥7.5% → Consider high-intensity statin
- Risk enhancers may escalate recommendation

## How to Run
bash
python "ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA-ACC/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Goff DC Jr, et al. 2013 ACC/AHA Guideline on the Assessment of Cardiovascular Risk.
   Circulation. 2014;129(25 Suppl 2):S49-S73.
2. Grundy SM, et al. 2018 AHA/ACC Guideline on the Management of Blood Cholesterol.
   Circulation. 2019;139(25):e1082-e1143.
3. Arnett DK, et al. 2019 ACC/AHA Guideline on the Primary Prevention of Cardiovascular
   Disease. Circulation. 2019;140(11):e596-e646.